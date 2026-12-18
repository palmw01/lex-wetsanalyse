"use client";

import { useEffect, useState } from "react";

import { Button, IcoonKnop } from "@/components/ui/Button";
import { Potlood } from "@/components/ui/Icoon";
import { KnopHelften } from "@/components/ui/Pagina";
import { foutTekst } from "@/lib/api";
import { Melding, MeldingActie } from "@/components/ui/Melding";
import { bewerkToets, isGewijzigd, standVerschil, type StandVerschil } from "@/lib/bewerken";

/** Eén manier van bewerken in heel Lex (4 nov 2026, naar het voorbeeld van Claude: een bericht ter plekke
 *  aanpassen). De knop *Bewerken* staat bij het blok zelf (`BewerkKnop`); de tekst wordt op dezelfde plek een
 *  invoerveld, met daaronder rechts *Annuleren* · *Opslaan* (`BewerkVoet`). Escape annuleert, Ctrl/⌘+Enter slaat op,
 *  Enter in een veld van één regel ook (`useBewerken().toetsen`). Een fout staat bij het veld, niet achter een
 *  venster. Geen pop-up om tekst te bewerken; een keuze die meteen geldt (een klasse, een rol) en een selectie in een
 *  boom (bronnen koppelen) vallen hierbuiten. */

/** *Bewerken*: alleen een potlood, in de vorm van elke icoonknop (`IcoonKnop`, zoals ⋯; besluit gebruiker 17 dec 2026),
 *  rechts in de kop van het blok of de rij. `wat` maakt de naam ("Deelvraag bewerken"), want dezelfde knop staat bij elk
 *  blok en een schermlezer moet horen bij welk; de tooltip zegt hetzelfde. */
export function BewerkKnop({ wat, onClick, disabled, className = "" }: {
  wat: string; onClick: () => void; disabled?: boolean; className?: string;
}) {
  return (
    <IcoonKnop onClick={onClick} disabled={disabled} aria-label={`${wat} bewerken`} title={`${wat} bewerken`} data-bewerk-knop
      className={className}>
      <Potlood className="text-base" />
    </IcoonKnop>
  );
}

/** De voet onder een veld dat je bewerkt: *Annuleren* (rustig) · *Opslaan* (primair) als gelijke helften over de breedte
 *  van het blok (`KnopHelften`, zoals *Valideren* · *Heropenen*; besluit gebruiker 17 dec 2026), onder elkaar als ze niet
 *  passen. Opslaan staat uit zolang er niets veranderd is, en zegt *Bezig…* tijdens het opslaan. `submit`: de voet staat
 *  in een `<form>`. */
export function BewerkVoet({ onAnnuleer, onOpslaan, bezig, gewijzigd, opslaanTekst = "Opslaan", submit = false, fout, conflict }: {
  onAnnuleer: () => void;
  onOpslaan?: () => void;
  bezig: boolean;
  gewijzigd: boolean;
  opslaanTekst?: string;
  submit?: boolean;
  fout?: string | null;
  /** `useBewerken().conflict`: een ander wijzigde het blok terwijl het openstond. */
  conflict?: BewerkConflict | null;
}) {
  return (
    <div className="mt-2" data-bewerk-voet>
      {conflict && <ConflictMelding conflict={conflict} />}
      {fout && <p role="alert" className="mb-2 text-sm text-fout">{fout}</p>}
      <KnopHelften>
        <Button type="button" variant="secondary" size="sm" onClick={onAnnuleer} disabled={bezig}>Annuleren</Button>
        <Button type={submit ? "submit" : "button"} size="sm" onClick={submit ? undefined : onOpslaan}
          disabled={bezig || !gewijzigd}>
          {bezig ? "Bezig…" : opslaanTekst}
        </Button>
      </KnopHelften>
    </div>
  );
}

/** Een ander wijzigde wat je bewerkt (review F4): wat er veranderde, en de keuze. */
export interface BewerkConflict {
  verschil: StandVerschil[];
  /** Hun stand in het veld: je eigen wijzigingen vervallen. */
  neemHunne: () => void;
  /** Je eigen stand houden; *Opslaan* overschrijft dan bewust de hunne. */
  houdMijne: () => void;
}

/** De melding bij een conflict: beide standen per veld, en *Hun stand overnemen* · *Mijn stand houden*. Tot je kiest,
 *  staat *Opslaan* uit. */
function ConflictMelding({ conflict }: { conflict: BewerkConflict }) {
  return (
    <Melding type="waarschuwing" compact className="mb-2" titel="Iemand anders wijzigde dit terwijl je het bewerkte." data-bewerk-conflict>
      {conflict.verschil.length > 0 && (
        <dl className="mt-1 space-y-1">
          {conflict.verschil.map((v) => (
            <div key={v.veld} data-conflict-veld={v.veld}>
              {v.veld && <dt className="font-medium">{v.veld}</dt>}
              <dd className="[overflow-wrap:anywhere]">Nu bewaard: {v.hun || "(leeg)"}</dd>
              <dd className="[overflow-wrap:anywhere]">Jouw stand: {v.jouw || "(leeg)"}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="mt-1">
        <MeldingActie onClick={conflict.neemHunne} data-conflict-hunne>Hun stand overnemen</MeldingActie>
        {" · "}
        <MeldingActie onClick={conflict.houdMijne} data-conflict-mijne>Mijn stand houden</MeldingActie>
        {" (opslaan overschrijft dan de hunne)"}
      </p>
    </Melding>
  );
}

/** Concept, open/dicht, opslaan en de toetsen van één bewerkveld. `opslaan` mag gooien: de fout blijft bij het veld en
 *  het veld blijft open. `onOnbewaard` meldt aan de bewaker van niet-bewaarde wijzigingen (`useOnbewaardBewaker`) of
 *  er iets openstaat dat nog niet bewaard is. `onAnnuleer` volgt elk annuleren, ook met Escape en met opslaan zonder
 *  wijziging: voor een formulier dat zijn eigenaar zelf laat verdwijnen (een stap van een scenario), zodat het niet
 *  zonder *Opslaan* blijft staan.
 *
 *  `kan` is de controle van de verplichte velden (een naam, een vindplaats): zolang hij `false` geeft, staat *Opslaan*
 *  uit (`magOpslaan`, voor `BewerkVoet gewijzigd`) en doet Ctrl/⌘+Enter niets. Zo bewaakt één predicaat knop én toets
 *  (codereview dec 2026, FC4). `nieuw`: een object dat nog niet bestaat, dus opslaan mag ook zonder wijziging.
 *
 *  Nooit stil overschrijven (review F4, 18 dec 2026): het blok onthoudt de stand waarop het openging. Verandert `begin`
 *  terwijl het open staat (een herlaadbeurt, of een 412 die de nieuwste stand laadt), dan geeft `conflict` beide standen
 *  en de keuze; tot de jurist kiest, staan *Opslaan* en Ctrl/⌘+Enter uit. Geef `BewerkVoet` daarom `conflict={b.conflict}`
 *  (`app/knoppen.test.ts` bewaakt dat). Zo zijn begrippen, regels en elk ander blok op dezelfde manier beschermd. */
export function useBewerken<T>({ begin, opslaan, onOnbewaard, onAnnuleer, kan, nieuw = false }: {
  begin: T;
  opslaan: (nu: T) => Promise<unknown> | unknown;
  onOnbewaard?: (onbewaard: boolean) => void;
  onAnnuleer?: () => void;
  kan?: (nu: T) => boolean;
  nieuw?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [concept, zet] = useState<T>(begin);
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  // De stand waarop het blok openging (of die de jurist na een conflict als basis koos).
  const [geopend, setGeopend] = useState<{ stand: T } | null>(null);
  const botst = open && !bezig && !nieuw && !!geopend && isGewijzigd(geopend.stand, begin);
  const conflict: BewerkConflict | null = botst ? {
    verschil: standVerschil(geopend!.stand, begin, concept),
    neemHunne: () => { zet(begin); setGeopend({ stand: begin }); },
    houdMijne: () => setGeopend({ stand: begin }),
  } : null;
  const gewijzigd = open && (isGewijzigd(begin, concept) || botst);
  const magOpslaan = open && !botst && (nieuw || gewijzigd) && (kan?.(concept) ?? true);
  useEffect(() => { onOnbewaard?.(gewijzigd); }, [gewijzigd, onOnbewaard]);
  const start = () => { zet(begin); setGeopend({ stand: begin }); setFout(null); setOpen(true); };
  const annuleer = () => { if (bezig) return; setOpen(false); setFout(null); setGeopend(null); zet(begin); onAnnuleer?.(); };
  const slaOp = async () => {
    if (bezig || botst) return;
    // Niets gewijzigd is annuleren: ook de eigenaar van het formulier hoort het (anders bleef het staan, dicht).
    if (!nieuw && !isGewijzigd(begin, concept)) { annuleer(); return; }
    if (kan && !kan(concept)) return;
    setBezig(true); setFout(null);
    try {
      const uit = await opslaan(concept);
      // `false` van de aanroeper: niet gelukt, maar de fout staat al elders (een `muteer` die zelf meldt).
      if (uit !== false) { setOpen(false); setGeopend(null); }
    } catch (e) {
      setFout(foutTekst(e, "Niet opgeslagen."));
    } finally {
      setBezig(false);
    }
  };
  /** `onKeyDown` voor een veld: `regel` = één regel (Enter slaat op). */
  const toetsen = (regel: boolean) => (e: React.KeyboardEvent) => {
    const wat = bewerkToets({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, shiftKey: e.shiftKey,
      isComposing: e.nativeEvent.isComposing }, regel);
    if (!wat) return;
    e.preventDefault();
    // Escape hoort bij dit veld: het pelt niet ook nog een paneel of venster af.
    e.stopPropagation();
    if (wat === "annuleren") annuleer();
    else void slaOp();
  };
  return { open, start, concept, zet, annuleer, slaOp, bezig, fout, gewijzigd, magOpslaan, toetsen, conflict };
}
