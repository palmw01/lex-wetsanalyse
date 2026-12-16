"use client";

import { useEffect, useRef, useState } from "react";

import { Diagram2c } from "@/components/annotaties/Diagram2c";
import { ImplicietePartijen, RelatieBlok, type RelatieBediening } from "@/components/annotaties/Relaties";
import { Button } from "@/components/ui/Button";
import { LaadStand } from "@/components/ui/LaadStand";
import { Leeg } from "@/components/ui/Leeg";
import { KlasseLabel, Sectie, StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { TekeningVenster } from "@/components/graaf/TekeningVenster";
import { aantal } from "@/lib/aantal";
import { TekstEnLijst } from "@/components/ui/TekstEnLijst";
import { weergaveVersie, type NodeImpliciet, type NodeWeergave } from "@/lib/annotatieNode";
import { gatPuntInhoud, knoopSleutel, rollenVerdeeld, type DiagramData, type DiagramKnoop, type DiagramSet, type Gat, type OntbrekendeRol,
  type Sluitendheid } from "@/lib/diagram2c";
import { besluitOpenPunt, foutTekst, maakOpenPunt } from "@/lib/api";
import { Input } from "@/components/ui/Field";
import { Uitklap } from "@/components/ui/Uitklap";
import { SluitendLabel } from "@/components/annotaties/SluitendLabel";
import { VraagLexKnop } from "@/components/werkplek/VraagLexKnop";

/** Wat er in een diagram gekozen is: een knoop, eventueel via een lijn (dan is die lijn gemarkeerd), of een ontbrekende
 *  rol (dan opent *Verbind met…* bij de centrale formulering, met het type voorgekozen). */
interface Keuze {
  diagram: string;
  knoop: DiagramKnoop;
  lijn?: string;
  rol?: OntbrekendeRol;
}

type Bediening = (laagId?: string) => RelatieBediening | undefined;

/** Het deel van de breedte voor het diagram, standaard: een tekening wordt in een smalle kolom onleesbaar klein. */
const DIAGRAM_AANDEEL = 70;

/** De tab *Diagram* van het annotatiepaneel: de samenhang van deelactiviteit 2c (Handleiding §3.4c) bij de bepaling in
 *  beeld. Elk diagram staat rond één centrale formulering – dezelfde keuze als het werkgebiedrapport – met wat de methode
 *  nog verwacht. Kies je een knoop of een lijn, dan staat ernaast (smal: eronder) het blok *Relaties* van die markering:
 *  daar verbind, beoordeel en wis je, met dezelfde handelingen als op de reviewkaart. Dezelfde indeling als tekst en
 *  kaartjes (`TekstEnLijst`), zodat het diagram in beeld blijft terwijl je werkt. Het diagram tekent wat is vastgelegd;
 *  na elke handeling haalt het zich opnieuw op. */
export function DiagramTab({ view, haal, gebruiker, bediening, impliciet, afronden, onToonInTekst, werkgebiedId }: {
  view: NodeWeergave;
  /** Het werkgebied van het gesprek: daar legt *Niet in deze tekst* het open punt vast. Zonder: alleen lezen. */
  werkgebiedId?: string | null;
  haal: (bronIri: string) => Promise<DiagramSet>;
  gebruiker?: string;
  /** Zonder (een afgeronde laag, een oude versie) is het diagram alleen te lezen. */
  bediening?: Bediening;
  impliciet?: { onMaak?: (invoer: { label: string; toelichting: string }) => Promise<void>; onWis?: (p: NodeImpliciet) => Promise<void> };
  /** Afronden is gevraagd: eerst de samenhang bekijken. */
  afronden?: boolean;
  onToonInTekst: (elementId: string) => void;
}) {
  const [set, setSet] = useState<DiagramSet>();
  const [fout, setFout] = useState("");
  const [keuze, setKeuze] = useState<Keuze>();
  const [poging, setPoging] = useState(0);
  const versie = weergaveVersie(view);
  const bron = view.doel.bron_iri;

  useEffect(() => {
    let actueel = true;
    haal(bron).then((s) => { if (actueel) { setSet(s); setFout(""); } })
      .catch((e) => { if (actueel) setFout(e instanceof Error ? e.message : "Het diagram kon niet worden geladen."); });
    return () => { actueel = false; };
  }, [haal, bron, versie, poging]);

  if (!set) {
    return <div className="p-5"><LaadStand wat="Het diagram" skelet="tekst" fout={fout} onOpnieuw={() => { setFout(""); setPoging((n) => n + 1); }} /></div>;
  }
  // Een keuze in een diagram dat er na een handeling niet meer is, vervalt.
  const gekozenDiagram = keuze && set.diagrammen.find((d) => d.diagram.centraal === keuze.diagram);
  // Een rol die inmiddels is vastgelegd, is geen opdracht meer: de keuze blijft, de hint en de voorkeur vervallen.
  const actief = gekozenDiagram && keuze
    ? (keuze.rol && !gekozenDiagram.ontbreekt_rollen.some((r) => r.label === keuze.rol!.label) ? { ...keuze, rol: undefined } : keuze)
    : undefined;

  const diagrammen = (
    <div className="space-y-4 p-4" data-diagram-tab>
      {afronden && (
        <Melding type="uitleg" compact>
          Bekijk eerst de samenhang: klopt elk diagram en staat erin wat de methode verwacht? Accordeer daarna met
          <span className="font-medium"> Annotatie accorderen</span> bovenaan.
        </Melding>
      )}
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      {/* *Werk dit diagram uit* (fase 4d, G11): de bepaling als onderwerp, in het werkgebied; Lex zet per formulering
          de stand van begrip, regel, voorbeeld en open punt op een rij (een suggestie bij de chip). */}
      {werkgebiedId && set.diagrammen.length > 0 && (
        <VraagLexKnop naam="Vraag Lex over dit diagram" onderwerp={{ soort: "bepaling", bron_iri: bron,
          label: view.doel.label || "", werkgebied_id: werkgebiedId, annotatie: true }} />
      )}
      {set.sluitendheid && set.sluitendheid.markeringen > 0 && (
        <SluitendBlok s={set.sluitendheid} werkgebiedId={werkgebiedId} onGewijzigd={() => setPoging((n) => n + 1)} />
      )}
      {set.diagrammen.length === 0 ? (
        <Leeg>
          Deze bepaling heeft nog geen rechtsbetrekking, rechtsfeit, afleidingsregel of voorwaarde: er is geen diagram
          (deelactiviteit 2c).
        </Leeg>
      ) : set.diagrammen.map((d) => (
        <DiagramKaart key={d.diagram.centraal} data={d} view={view} keuze={actief?.diagram === d.diagram.centraal ? actief : undefined}
          onKies={setKeuze} bediening={bediening} />
      ))}
      {(set.los ?? []).length > 0 && (
        <Sectie niveau={3} titel="Hangt aan geen centrale formulering" className="rounded-kaart border border-line p-3" data-diagram-los>
          <p className="mb-2 text-xs text-muted">
            Deze markeringen staan in geen diagram en hebben geen relatie. Leg de relatie, of beoordeel of de markering
            nodig is (deelactiviteit 2c: alleen wat aan een centrale klasse hangt, doet mee).
          </p>
          <ul className="space-y-1 text-sm">
            {(set.los ?? []).map((m) => (
              <li key={m.id} className="flex flex-wrap items-center gap-1.5">
                <KlasseLabel klasse={m.klasse} />
                <button type="button" className="text-left underline-offset-2 hover:underline" onClick={() => onToonInTekst(m.id)}>
                  “{m.tekst.length > 90 ? `${m.tekst.slice(0, 87)}…` : m.tekst}”
                </button>
              </li>
            ))}
          </ul>
        </Sectie>
      )}
      {impliciet && (impliciet.onMaak || (view.impliciet ?? []).length > 0) && (
        <ImplicietePartijen partijen={view.impliciet ?? []} gebruiker={gebruiker} onMaak={impliciet.onMaak} onWis={impliciet.onWis} />
      )}
    </div>
  );
  const keuzeKolom = (
    <div className="p-4" data-diagram-keuze>
      {actief ? (
        <Gekozen keuze={actief} view={view} gebruiker={gebruiker} bediening={bediening} onToonInTekst={onToonInTekst}
          onSluit={() => setKeuze(undefined)} />
      ) : set.diagrammen.length > 0 && (
        <Leeg klein>
          Kies een knoop of een relatie in het diagram om haar relaties te zien en te bewerken, of vul aan wat nog niet is
          vastgelegd. Een gestippelde lijn is een voorstel van Lex.
        </Leeg>
      )}
    </div>
  );
  return <TekstEnLijst tekst={diagrammen} lijst={keuzeKolom} standaard={DIAGRAM_AANDEEL} opslag="lex.diagram.aandeel"
    label="Verdeling tussen diagram en relaties" smal="doorlopend" />;
}

function DiagramKaart({ data, view, keuze, onKies, bediening }: {
  data: DiagramData;
  view: NodeWeergave;
  keuze?: Keuze;
  onKies: (k: Keuze | undefined) => void;
  bediening?: Bediening;
}) {
  const d = data.diagram;
  // *Groot bekijken*: alleen dit diagram in een venster boven de pagina (`TekeningVenster`).
  const [groot, setGroot] = useState(false);
  const centraal = d.knopen.find((k) => k.soort === "element" && k.id === d.centraal)!;
  const tekst = centraal.tekst.length > 90 ? `${centraal.tekst.slice(0, 87)}…` : centraal.tekst;
  const kanBewerken = !!bediening?.(view.elementen.find((e) => e.id === d.centraal)?.laag_id);
  const { gaten, naTeGaan } = rollenVerdeeld(data.ontbreekt_rollen);
  // Een ontbrekende rol hoort bij haar knoop (de centrale formulering of een andere uitgewerkte knoop).
  const knoopVan = (r: OntbrekendeRol) => d.knopen.find((k) => k.soort === "element" && k.id === r.knoop) ?? centraal;
  const kies = (k: Keuze) => onKies(keuze && knoopSleutel(keuze.knoop) === knoopSleutel(k.knoop) && keuze.lijn === k.lijn
    && keuze.rol?.label === k.rol?.label ? undefined : k);

  return (
    <Sectie niveau={3} titel={<>Rond {d.klasse.toLowerCase()} <span className="font-normal text-muted">“{tekst}”</span></>}
      className="rounded-kaart border border-line bg-surface/40 p-3" data-diagram-kaart={d.centraal} data-tour="diagram">
      <div className="rounded-knop border border-line bg-paper p-2">
        <Diagram2c data={data} label={`Diagram rond de ${d.klasse.toLowerCase()} “${tekst}”. Kies een knoop of een relatie om haar te bewerken.`}
          gekozenKnoop={keuze ? knoopSleutel(keuze.knoop) : undefined} gekozenLijn={keuze?.lijn}
          onKiesKnoop={(knoop) => kies({ diagram: d.centraal, knoop })}
          onTerug={keuze ? () => onKies(undefined) : undefined}
          onGroot={() => setGroot(true)}
          onKiesLijn={(l) => {
            // Een lijn kies je via haar kant in deze bepaling: daar staat ze in het blok *Relaties*.
            const hier = (id: string) => view.elementen.some((e) => e.id === id);
            const kant = hier(l.van) ? l.van : l.naar;
            const knoop = d.knopen.find((k) => k.id === kant);
            if (knoop) kies({ diagram: d.centraal, knoop, lijn: l.relatie_id });
          }} />
      </div>
      {groot && (
        <TekeningVenster titel={<>Rond {d.klasse.toLowerCase()} <span className="font-normal text-muted">“{tekst}”</span></>}
          omschrijving={`${aantal(data.diagram.knopen.length, "formulering", "formuleringen")} en ${aantal(data.lijnen.length, "relatie", "relaties")} in deze bepaling${gaten.length ? `; nog niet vastgelegd: ${gaten.map((r) => r.label).join(", ")}` : ""}.`}
          onSluit={() => setGroot(false)}>
          <Diagram2c data={data} venster label={`Diagram rond de ${d.klasse.toLowerCase()} “${tekst}”, groot.`}
            gekozenKnoop={keuze ? knoopSleutel(keuze.knoop) : undefined} gekozenLijn={keuze?.lijn} />
        </TekeningVenster>
      )}
      {([["Nog niet vastgelegd:", gaten, "data-ontbreekt"], ["Na te gaan:", naTeGaan, "data-na-te-gaan"]] as const).map(([kop, rollen, attr]) =>
        rollen.length > 0 && (
          <div key={attr} className="flex flex-wrap items-center gap-1.5 text-xs" {...{ [attr]: "" }}>
            <span className="text-muted">{kop}</span>
            {rollen.map((r) => (
              kanBewerken ? (
                <Button key={r.label} size="xs" variant={attr === "data-ontbreekt" ? "secondary" : "ghost"}
                  aria-pressed={keuze?.rol?.label === r.label}
                  title={`Leg de relatie: ${r.label}`} onClick={() => kies({ diagram: d.centraal, knoop: knoopVan(r), rol: r })}>
                  + {r.label}
                </Button>
              ) : <StatusLabel key={r.label} klein>{r.label}</StatusLabel>
            ))}
          </div>
        ))}
    </Sectie>
  );
}

/** Naast het diagram: de gekozen markering met haar relaties. Een markering in een andere bepaling bewerk je daar. */
function Gekozen({ keuze, view, gebruiker, bediening, onToonInTekst, onSluit }: {
  keuze: Keuze;
  view: NodeWeergave;
  gebruiker?: string;
  bediening?: Bediening;
  onToonInTekst: (elementId: string) => void;
  onSluit: () => void;
}) {
  const k = keuze.knoop;
  const element = k.soort === "element" ? view.elementen.find((e) => e.id === k.id) : undefined;
  const ref = useRef<HTMLDivElement>(null);
  // Smal staat de keuze onder het diagram: breng haar in beeld (en het formulier, bij een ontbrekende rol).
  useEffect(() => { ref.current?.scrollIntoView?.({ block: "nearest" }); }, [k.id, keuze.lijn, keuze.rol?.label]);
  return (
    <div ref={ref} className="rounded-knop border border-line bg-paper p-3" data-diagram-gekozen={knoopSleutel(k)}>
      {/* De klasse en de knoppen op één regel, het citaat eronder over de volle breedte: de kolom is smal. */}
      <div className="flex flex-wrap items-center gap-2">
        {k.klasse && <KlasseLabel klasse={k.klasse} klein />}
        {k.soort === "impliciet" && <StatusLabel klein>impliciet</StatusLabel>}
        <span className="ml-auto flex gap-1">
          {element && <Button size="xs" variant="ghost" onClick={() => onToonInTekst(element.id)}>Toon in de tekst</Button>}
          <Button size="xs" variant="ghost" onClick={onSluit} aria-label="Keuze opheffen">Sluiten</Button>
        </span>
      </div>
      <p className="mt-1 text-sm">
        {k.soort === "impliciet" ? <span className="font-medium">{k.tekst}</span> : <>“{k.tekst}”</>}
        {k.elders && <span className="text-muted"> · {k.elders}</span>}
      </p>
      {keuze.rol && (
        <p className="mt-2 text-xs text-muted">
          Leg de relatie <span className="text-ink">{keuze.rol.label}</span>: kies de markering die die rol heeft.
        </p>
      )}
      {element ? (
        <RelatieBlok key={`${element.id}:${keuze.rol?.label ?? ""}`} view={view} elementId={element.id} gebruiker={gebruiker}
          bediening={bediening?.(element.laag_id)} zonderDiagram gemarkeerd={keuze.lijn}
          voorkeur={keuze.rol ? { codes: keuze.rol.codes, sleutel: keuze.rol.label } : undefined} />
      ) : (
        <p className="mt-2 text-xs text-muted">
          {k.soort === "impliciet"
            ? "Een impliciete partij heeft geen eigen relaties-blok: kies de markering aan de andere kant van de lijn."
            : "Deze markering staat in een andere bepaling. Open die bepaling om haar relaties te bewerken."}
        </p>
      )}
    </div>
  );
}

/** De maat per bepaling boven de diagrammen (skill relaties.md §De maat per bepaling en §Een gat afhandelen): het label,
 *  de gaten met hun open punt, en per gat *Niet in deze tekst…* in een werkgebied: een open punt *gat in de annotatie*,
 *  meteen besloten met de reden. Een relatie leggen gaat in het diagram zelf (*Nog niet vastgelegd*). */
function SluitendBlok({ s, werkgebiedId, onGewijzigd }: { s: Sluitendheid; werkgebiedId?: string | null; onGewijzigd: () => void }) {
  return (
    <Sectie niveau={3} titel={<span className="flex items-center gap-2">Samenhang van de bepaling <SluitendLabel s={s} /></span>}
      className="rounded-kaart border border-line p-3" data-sluitend-blok>
      <p className="mb-2 text-xs text-muted">
        {aantal(s.verbonden, "markering hangt", "markeringen hangen")} van de {s.markeringen} aan een centrale formulering.
        {s.na_te_gaan > 0 && ` ${aantal(s.na_te_gaan, "verband", "verbanden")} om na te gaan.`}
      </p>
      {s.gaten.length > 0 && (
        <ul className="space-y-2 text-sm" data-gaten>
          {s.gaten.map((g) => <GatRij key={`${g.knoop}:${g.rol}`} gat={g} werkgebiedId={werkgebiedId} onGewijzigd={onGewijzigd} />)}
        </ul>
      )}
      {s.besloten.length > 0 && (
        <Uitklap vorm="regel" samenvatting={`Besloten (${s.besloten.length})`} className="mt-2">
          <ul className="space-y-1 text-xs text-muted">
            {s.besloten.map((g) => <li key={`${g.knoop}:${g.rol}`}>{g.label}{g.afgeleid_begrip
              ? ` – vastgelegd als begrip “${g.afgeleid_begrip.naam}” (afgeleid)`
              : g.open_punt?.vraag ? ` – ${g.open_punt.vraag}` : ""}</li>)}
          </ul>
        </Uitklap>
      )}
    </Sectie>
  );
}

/** Het besluit bij *Niet in deze tekst…* zonder reden (de reden is optioneel, besluit 10 dec 2026). */
export const GAT_ZONDER_REDEN = "De tekst van deze bepaling draagt dit niet.";

function GatRij({ gat, werkgebiedId, onGewijzigd }: { gat: Gat; werkgebiedId?: string | null; onGewijzigd: () => void }) {
  const [open, setOpen] = useState(false);
  const [reden, setReden] = useState("");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState("");
  async function leg() {
    if (!werkgebiedId) return;
    setBezig(true); setFout("");
    try {
      const p = await maakOpenPunt(werkgebiedId, gatPuntInhoud(gat));
      // De reden is optioneel, maar een besluit zonder lezingen rust op zijn motivering: zonder reden een vaste zin.
      await besluitOpenPunt(werkgebiedId, p.id, p.revisie, { gekozen: "", motivering: reden.trim() || GAT_ZONDER_REDEN, methode: null });
      setOpen(false); onGewijzigd();
    } catch (e) {
      setFout(foutTekst(e, "Het besluit is niet vastgelegd."));
    } finally {
      setBezig(false);
    }
  }
  return (
    <li className="flex flex-col gap-1" data-gat={`${gat.knoop}:${gat.rol}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <span>{gat.label}</span>
        {gat.open_punt && <StatusLabel klein toon="geel" uitleg={gat.open_punt.vraag}>open punt</StatusLabel>}
        {werkgebiedId && !gat.open_punt && !open && (
          <Button size="xs" variant="ghost" onClick={() => setOpen(true)}>Niet in deze tekst…</Button>
        )}
      </div>
      {open && (
        <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center">
          <Input aria-label={`Waarom draagt de tekst dit niet: ${gat.label}`} placeholder="Waarom niet, optioneel (bijv. staat in een andere regeling)"
            value={reden} onChange={(e) => setReden(e.target.value)} className="sm:flex-1"
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void leg(); } if (e.key === "Escape") setOpen(false); }} />
          <Button size="xs" variant="secondary" disabled={bezig} onClick={() => void leg()}>{bezig ? "Bezig…" : "Vastleggen"}</Button>
          <Button size="xs" variant="ghost" onClick={() => setOpen(false)}>Annuleren</Button>
        </div>
      )}
      {fout && <Melding type="fout" compact>{fout}</Melding>}
    </li>
  );
}
