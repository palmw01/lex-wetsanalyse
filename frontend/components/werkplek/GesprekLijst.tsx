"use client";

import { tijdOfDag } from "@/lib/datum";
import { Leeg } from "@/components/ui/Leeg";
import { LaadStand } from "@/components/ui/LaadStand";
import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Archief, ChevronOmlaag, Mapje, Plus } from "@/components/ui/Icoon";
import { MeerKnop } from "@/components/ui/MeerMenu";
import { MENU_PANEEL } from "@/components/ui/Menu";
import { BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { GesprekStatus } from "@/components/ui/GesprekStatus";
import { GesprekActies } from "@/components/werkplek/GesprekActies";
import { bewaarDicht, deelIn, leesDicht } from "@/lib/gesprekGroepen";
import { STAND_TEKST, type TaakStand } from "@/lib/delegatie";
import type { GesprekRunStand } from "@/lib/runStanden";
import type { GesprekSamenvatting } from "@/lib/types";
import { focusBijOpenen } from "@/lib/focusBijOpenen";

function korteDatum(iso?: string): string {
  return tijdOfDag(iso);
}

/** Een lijst die per pagina groeit. `lijst: null` = nog niet opgehaald. */
interface Gepagineerd {
  lijst: GesprekSamenvatting[] | null;
  meer: boolean;
  laden: boolean;
  fout: string | null;
  onMeer: () => void;
}

/** Wat de sidebar ophaalt naast de actieve gesprekken: of er meer zijn, het archief (apart, pas bij openen) en de
 *  zoekresultaten. Zonder (de rondleiding) is `gesprekken` alles, en deelt de lijst zelf het archief af. */
export interface GesprekLijstStand {
  meer: boolean;
  onMeer: () => void;
  archief: Gepagineerd & { open: boolean; onWissel: () => void };
  zoek: Gepagineerd & { term: string; onTerm: (term: string) => void };
  /** Per gesprek: Lex is bezig, of er staat een antwoord dat je nog niet zag (E6, `useRunStanden`). */
  runStanden?: Record<string, GesprekRunStand>;
  /** Per deelgesprek de stand van zijn subagent of regie (ADR-016 §A5, `useDelegatieStanden`). */
  delegatieStanden?: Record<string, TaakStand>;
}

interface Props {
  gesprekken: GesprekSamenvatting[];
  stand?: GesprekLijstStand;
  activeId?: string | null;
  onOpen: (id: string) => void;
  onHernoem: (id: string, titel: string) => void;
  onVerwijder: (id: string) => void;
  onArchiveer: (id: string, gearchiveerd: boolean) => void;
  onVerplaats: (id: string, werkgebiedId: string) => void;
  /** Een nieuw gesprek dat meteen bij dit werkgebied hoort. */
  onNieuwInWerkgebied?: (werkgebiedId: string) => void;
  /** Eerste fetch loopt nog: toon skeleton-rijen i.p.v. de lege-staat. */
  laden?: boolean;
  /** De lijst kon niet geladen worden: dan geen "Nog geen gesprekken", maar de reden en opnieuw proberen. */
  laadFout?: string | null;
  onOpnieuw?: () => void;
}

type RijActies = Pick<Props, "onOpen" | "onHernoem" | "onVerwijder" | "onArchiveer" | "onVerplaats">;

const KOP = "px-2 pb-1 pt-3 text-3xs font-semibold uppercase tracking-wide text-faint";

/** *Meer laden* onder een lijst die niet in één keer kwam: zonder deze knop verdween een ouder gesprek stil (UI-02). */
function MeerLaden({ laden, onMeer }: { laden: boolean; onMeer: () => void }) {
  return (
    <div className="px-1 pt-1">
      <Button size="sm" variant="secondary" onClick={onMeer} disabled={laden} data-meer-laden>
        {laden ? "Laden…" : "Meer laden"}
      </Button>
    </div>
  );
}

/** Eén keer per id, in volgorde: een gesprek dat je net archiveerde staat even in twee lijsten. */
function uniek(lijst: GesprekSamenvatting[]): GesprekSamenvatting[] {
  const gezien = new Set<string>();
  return lijst.filter((g) => !gezien.has(g.id) && Boolean(gezien.add(g.id)));
}

const MELDING = "px-2 py-1.5 text-xs text-muted";

/** De gesprekken in de sidebar (spoor G1), zoals een project-app: per werkgebied een uitklapbare
 *  groep met de eigen gesprekken erin, daaronder de losse gesprekken (*Recente gesprekken*) en
 *  ingeklapt het archief. Een klik opent altijd dezelfde werkplek; de groep bepaalt alleen welke
 *  context Lex meekrijgt. Met een zoekterm staan alleen de treffers er, actief en gearchiveerd. */
export function GesprekLijst({ gesprekken, stand, activeId, onNieuwInWerkgebied, laden, laadFout, onOpnieuw, ...acties }: Props) {
  const archiefLijst = stand?.archief.lijst;
  const indeling = useMemo(() => deelIn(uniek([...gesprekken, ...(archiefLijst ?? [])])), [gesprekken, archiefLijst]);
  const [dicht, setDicht] = useState<Set<string>>(() => new Set());
  // Alleen zonder `stand` (de rondleiding) houdt de lijst zelf bij of het archief openstaat.
  const [archiefOpenLokaal, setArchiefOpenLokaal] = useState(false);
  const archiefOpen = stand ? stand.archief.open : archiefOpenLokaal;
  const wisselArchief = stand ? stand.archief.onWissel : () => setArchiefOpenLokaal((v) => !v);
  // Na het mounten: de server kent `localStorage` niet, en een verschil tussen server- en
  // client-render geeft een hydratiefout.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setDicht(leesDicht()), []);

  function wissel(id: string) {
    setDicht((oud) => {
      const nieuw = new Set(oud);
      if (nieuw.has(id)) nieuw.delete(id);
      else nieuw.add(id);
      bewaarDicht(nieuw);
      return nieuw;
    });
  }

  const rijen = (lijst: GesprekSamenvatting[], toonPlek = false) => (
    <ul className="flex flex-col gap-0.5">
      {lijst.map((g) => (
        <Rij key={g.id} gesprek={g} actief={g.id === activeId} acties={acties} toonPlek={toonPlek}
          status={stand?.runStanden?.[g.id]} delegatie={stand?.delegatieStanden?.[g.id]} />
      ))}
    </ul>
  );

  const zoek = stand?.zoek;
  if (zoek && zoek.term.trim()) {
    return (
      <section aria-label="Zoekresultaten" data-groep="zoek" className="flex flex-col">
        <p className={KOP}>Zoekresultaten</p>
        {zoek.fout ? (
          <p className={MELDING} role="status">{zoek.fout}</p>
        ) : zoek.lijst === null ? (
          <p className={MELDING} role="status">Zoeken…</p>
        ) : zoek.lijst.length === 0 ? (
          <p className={MELDING} role="status">Geen gesprekken gevonden.</p>
        ) : (
          <>
            {rijen(zoek.lijst, true)}
            {zoek.meer && <MeerLaden laden={zoek.laden} onMeer={zoek.onMeer} />}
          </>
        )}
      </section>
    );
  }

  if (gesprekken.length === 0 && (laden || laadFout)) {
    return (
      <div className="px-1 py-1" data-gesprekken-fout={laadFout && !laden ? "" : undefined}>
        <LaadStand wat="De gesprekken" skelet="rijen" compact fout={laden ? null : laadFout} onOpnieuw={onOpnieuw} />
      </div>
    );
  }

  const archief = stand?.archief;
  // Het aantal pas als het bekend is: het archief komt pas bij openen, en kan groter zijn dan één pagina.
  const archiefTeller = !archief
    ? ` (${indeling.archief.length})`
    : archief.lijst === null ? "" : ` (${indeling.archief.length}${archief.meer ? "+" : ""})`;
  const toonArchiefKop = Boolean(archief) || indeling.archief.length > 0;

  return (
    <div className="flex flex-col" data-gesprekken>
      {gesprekken.length === 0 && !archiefLijst?.length ? (
        <Leeg klein className="px-2 py-3">Nog geen gesprekken.</Leeg>
      ) : (
        <>
          {indeling.werkgebieden.length > 0 && (
            <section aria-label="Gesprekken per werkgebied" data-groep="werkgebieden">
              <p className={KOP}>Werkgebieden</p>
              {indeling.werkgebieden.map((w) => {
                const open = !dicht.has(w.id);
                return (
                  <div key={w.id} className="mb-0.5" data-werkgebied-groep={w.id}>
                    <div className="group flex items-center rounded-lg hover:bg-paper">
                      <button
                        type="button"
                        onClick={() => wissel(w.id)}
                        aria-expanded={open}
                        className="focus-ring flex min-h-[32px] min-w-0 flex-1 items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-sm font-medium text-ink coarse:min-h-[44px]"
                      >
                        <ChevronOmlaag className={`text-faint transition-transform ${open ? "" : "-rotate-90"}`} />
                        <Mapje className="text-lint" />
                        <span className="truncate">{w.naam}</span>
                      </button>
                      {onNieuwInWerkgebied && (
                        <button
                          type="button"
                          onClick={() => onNieuwInWerkgebied(w.id)}
                          aria-label={`Nieuw gesprek in ${w.naam}`}
                          title="Nieuw gesprek in dit werkgebied"
                          className="focus-ring mr-1 rounded p-1 text-muted opacity-100 hover:text-lint lg:opacity-0 lg:group-hover:opacity-100 lg:focus:opacity-100"
                        >
                          <Plus />
                        </button>
                      )}
                    </div>
                    {open && <div className="ml-3 border-l border-line pl-1">{rijen(w.gesprekken)}</div>}
                  </div>
                );
              })}
            </section>
          )}

          <section aria-label="Recente gesprekken" data-groep="recent">
            <p className={KOP}>Recente gesprekken</p>
            {indeling.recent.length > 0 ? rijen(indeling.recent) : (
              <p className={MELDING}>Geen losse gesprekken.</p>
            )}
          </section>

          {/* Eén *Meer laden* voor de actieve gesprekken: de pagina loopt over werkgebieden en losse heen. */}
          {stand?.meer && <MeerLaden laden={Boolean(laden)} onMeer={stand.onMeer} />}
        </>
      )}

      {toonArchiefKop && (
        <section aria-label="Archief" data-groep="archief" className="mt-2">
          <button
            type="button"
            onClick={wisselArchief}
            aria-expanded={archiefOpen}
            className={`focus-ring flex w-full items-center gap-1.5 rounded-md ${KOP} hover:text-muted`}
          >
            <ChevronOmlaag className={`transition-transform ${archiefOpen ? "" : "-rotate-90"}`} />
            <Archief /> Archief{archiefTeller}
          </button>
          {archiefOpen && (
            archief?.fout ? (
              <p className={MELDING} role="status">{archief.fout}</p>
            ) : archief && archief.lijst === null ? (
              <p className={MELDING} role="status">Laden…</p>
            ) : indeling.archief.length === 0 ? (
              <p className={MELDING}>Geen gearchiveerde gesprekken.</p>
            ) : (
              <>
                {rijen(indeling.archief)}
                {archief?.meer && <MeerLaden laden={archief.laden} onMeer={archief.onMeer} />}
              </>
            )
          )}
        </section>
      )}
    </div>
  );
}

function Rij({ gesprek, actief, acties, toonPlek = false, status, delegatie }: {
  gesprek: GesprekSamenvatting; actief: boolean; acties: RijActies;
  status?: GesprekRunStand;
  /** Een deelgesprek: de stand van zijn subagent of regie. */
  delegatie?: TaakStand;
  /** In de zoekresultaten staan alle groepen door elkaar: daar zegt de rij waar het gesprek staat. */
  toonPlek?: boolean;
}) {
  const [menu, setMenu] = useState(false);
  const label = gesprek.titel || "Nieuw gesprek";
  // Eén manier van bewerken (4 nov 2026): ter plekke, met Annuleren · Opslaan; Enter slaat op, Escape annuleert.
  const bw = useBewerken({ begin: gesprek.titel, opslaan: (t: string) => { acties.onHernoem(gesprek.id, t.trim()); }, kan: (t) => !!t.trim() });

  if (bw.open) {
    return (
      <li className="px-1 py-0.5" data-bewerken>
        <input
          ref={focusBijOpenen}
          aria-label="Naam van het gesprek"
          value={bw.concept}
          onChange={(e) => bw.zet(e.target.value)}
          onKeyDown={bw.toetsen(true)}
          className="w-full rounded-field border border-lint bg-paper px-2 py-1.5 text-sm text-ink focus:outline-none"
        />
        <BewerkVoet conflict={bw.conflict} onAnnuleer={bw.annuleer} onOpslaan={() => void bw.slaOp()} bezig={bw.bezig}
          gewijzigd={bw.magOpslaan} />      </li>
    );
  }

  return (
    <li data-gesprek-rij={gesprek.id} {...(gesprek.ouder_id ? { "data-deelgesprek": gesprek.ouder_id } : {})}
      className={gesprek.ouder_id ? "ml-4 border-l border-line pl-1" : undefined}>
      <div
        className={`group relative flex items-center rounded-lg transition-colors ${
          actief ? "bg-lint/10" : "hover:bg-paper"
        }`}
      >
        <button
          type="button"
          onClick={() => acties.onOpen(gesprek.id)}
          aria-current={actief ? "page" : undefined}
          className="min-w-0 flex-1 px-2.5 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-lint"
        >
          <span className="flex items-center gap-1.5">
            <span className={`min-w-0 truncate text-sm ${actief ? "font-medium text-lint" : "text-ink"}`}>
              {label}
            </span>
            {status && <GesprekStatus stand={status} />}
          </span>
          {/* Op de actieve rij (bg-lint/10) haalt faint de 4,5:1 niet: daar muted. */}
          <span className={`mt-0.5 block text-3xs ${actief ? "text-muted" : "text-faint"}`}>
            {gesprek.aantal_berichten} berichten{korteDatum(gesprek.updated) ? ` · ${korteDatum(gesprek.updated)}` : ""}
            {toonPlek && (gesprek.gearchiveerd ? " · archief" : gesprek.werkgebied_naam ? ` · ${gesprek.werkgebied_naam}` : "")}
            {delegatie && (
              <span data-deelgesprek-stand={delegatie}
                className={delegatie === "vraag" ? "font-medium text-aandacht-geel-tekst" : undefined}>
                {` · ${STAND_TEKST[delegatie]}`}
              </span>
            )}
          </span>
        </button>
        {/* Alleen op fijne pointers verborgen tot hover; op touch altijd zichtbaar. */}
        <MeerKnop label={`Acties voor ${label}`} open={menu} onClick={() => setMenu((v) => !v)}
          className={`mr-1.5 transition-opacity ${menu ? "opacity-100" : "opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:focus:opacity-100"}`} />
      </div>
      {menu && (
        <div className={`mx-1 mb-1 ${MENU_PANEEL}`}>
          <GesprekActies
            werkgebiedId={gesprek.werkgebied_id}
            gearchiveerd={Boolean(gesprek.gearchiveerd)}
            onHernoem={bw.start}
            onArchiveer={(a) => acties.onArchiveer(gesprek.id, a)}
            onVerplaats={(w) => acties.onVerplaats(gesprek.id, w)}
            onVerwijder={() => acties.onVerwijder(gesprek.id)}
            onKlaar={() => setMenu(false)}
          />
        </div>
      )}
    </li>
  );
}
