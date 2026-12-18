"use client";

import { useId, useMemo, useState } from "react";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { Button } from "@/components/ui/Button";
import { ButtonRow } from "@/components/ui/ButtonRow";
import { Input, Select } from "@/components/ui/Field";
import { Leeg } from "@/components/ui/Leeg";
import { StatusLabel } from "@/components/ui/Lijst";
import { Melding } from "@/components/ui/Melding";
import { BegripVerwijzing } from "@/components/werkgebieden/BegripVerwijzing";
import { ObjectBlok, type ObjectWeergaveVorm } from "@/components/werkgebieden/ObjectBlok";
import { foutTekst, maakOpenPunt } from "@/lib/api";
import { nieuwePuntInhoud } from "@/lib/openPunten";
import {
  MAX_VOORBEELDEN, ONBEKEND, OORDEEL_LABEL, OORDEEL_TOON, gevalKeuzes, gevallenZonderJa, gevallenZonderLabel, verwijderKolom, invoerRijen, kolommen,
  openPuntVraag, redenenNietRekenen, teOpslaan, toonWaarde, veldVoor, voegKolomToe, voorbeeldSignalen, voorspellingTekst,
  voorspellingVan, waardeVan, wijktAf, zetVeld, zetWaarde,
  type InvoerRij, type VoorbeeldBereik, type Kolom, type RegelVoorbeeld, type RegelVoorbeeldOordeel, type VoorbeeldRegel,
} from "@/lib/regelVoorbeelden";
import { scrollVlak } from "@/lib/scrollVlak";
import type { Waardebereik } from "@/lib/types";

const KOP = "px-2 py-1.5 text-left align-top font-medium text-ink";
const CEL = "px-2 py-1.5 align-top";

/** De voorbeelden van een afleidingsregel als de tabel van het boek (ADR-021 §5, tabel 3.4): een kolom per voorbeeld,
 *  een rij per invoervariabele (de invoer en parameters uit de relaties van de regel, de naam als link naar het begrip),
 *  de uitvoer met wat code voorspelt en een markering als dat afwijkt, het oordeel *juridisch juist?* en daaronder de
 *  toelichting per voorbeeld als voetnoot. Bewerken gaat ter plekke (`useBewerken`): kolommen toevoegen en verwijderen en
 *  waarden invullen; de PATCH met `voorbeelden` doet de aanroeper (`onOpslaan`). Het oordeel geef je per kolom
 *  (`onOordeel`); bij *nee* maakt *Open punt maken* een open punt aan de regel (of aan het gekozen geval). De rekenkern
 *  staat in `lib/regelVoorbeelden.ts`. */
export function RegelVoorbeelden({ regel, onOpslaan, onOordeel, alleenLezen, weergave, onNaarBegrip, onOpenPunt, vanLex, onOnbewaard }: {
  regel: VoorbeeldRegel;
  /** De PATCH met het deel `voorbeelden`; mag gooien (de fout blijft bij de tabel). */
  onOpslaan: (voorbeelden: RegelVoorbeeld[]) => Promise<unknown> | unknown;
  /** Het oordeel van voorbeeld `nr` (vanaf 1), via `…/voorbeelden/{nr}/oordeel`. */
  onOordeel: (nr: number, oordeel: RegelVoorbeeldOordeel, toelichting?: string) => Promise<unknown> | unknown;
  alleenLezen: boolean;
  /** Op de pagina een kaart; in het smalle paneel een sectie, en de tabel scrolt horizontaal. */
  weergave: ObjectWeergaveVorm;
  /** Naast het gesprek: een begrip opent in het paneel in plaats van als pagina. */
  onNaarBegrip?: (begripId: string) => void;
  /** Na een nieuw open punt: de open punten van de regel opnieuw laden. */
  onOpenPunt?: () => void;
  /** De voorstellen van Lex onder de tabel (bijlage B): een rij met de voorspelling van code naast de uitvoer van Lex. */
  vanLex?: React.ReactNode;
  /** Meldt bij de bewaker of de tabel onbewaarde wijzigingen heeft, zoals elk ander blok (review F5). */
  onOnbewaard?: (onbewaard: boolean) => void;
}) {
  const voorbeelden = regel.inhoud.voorbeelden;
  const begin = useMemo(() => kolommen(voorbeelden), [voorbeelden]);
  const b = useBewerken<Kolom[]>({ begin, onOnbewaard, opslaan: (k) => onOpslaan(teOpslaan(k, voorbeelden)) });
  const rijen = useMemo(() => invoerRijen(regel), [regel]);
  const gevallen = gevalKeuzes(regel);
  const k = b.open ? b.concept : begin;
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState<number | null>(null);
  const [punten, setPunten] = useState<Record<number, "bezig" | "gemaakt">>({});

  const oordeel = async (nr: number, o: RegelVoorbeeldOordeel) => {
    setBezig(nr); setFout(null);
    try { await onOordeel(nr, o); } catch (e) { setFout(foutTekst(e, "Het oordeel is niet vastgelegd.")); } finally { setBezig(null); }
  };
  const openPunt = async (nr: number, v: RegelVoorbeeld) => {
    setPunten((p) => ({ ...p, [nr]: "bezig" })); setFout(null);
    try {
      await maakOpenPunt(regel.werkgebied_id, nieuwePuntInhoud({ soort: "regel", id: regel.id }, {
        soort: "onderzoekspunt", vraag: openPuntVraag(nr, v), toelichting: v.toelichting, geval: v.geval, lezingen: [],
      }));
      setPunten((p) => ({ ...p, [nr]: "gemaakt" }));
      onOpenPunt?.();
    } catch (e) {
      setPunten((p) => { const { [nr]: _, ...rest } = p; return rest; });
      setFout(foutTekst(e, "Het open punt is niet vastgelegd."));
    }
  };

  const uitvoerBereik = regel.relaties.uitvoer?.waardebereik ?? null;
  const redenen = b.open ? [] : redenenNietRekenen(regel);
  const signalen = voorbeeldSignalen(regel);
  const zonderJa = gevallenZonderJa(regel);
  const zonderLabel = gevallenZonderLabel(regel);
  const voetnoten = k.map((x, i) => ({ nr: i + 1, tekst: x.voorbeeld.toelichting.trim() })).filter((x) => x.tekst);

  return (
    <ObjectBlok weergave={weergave} titel="Voorbeelden" telling={voorbeelden.length} aria-label="Voorbeelden"
      data-blok="voorbeelden" data-regel-voorbeelden
      toelichting={toelichtingTekst(voorbeelden.length, zonderJa, gevallen.length > 0)}
      acties={!alleenLezen && !b.open ? <BewerkKnop wat="Voorbeelden" onClick={b.start} /> : undefined}>
      {redenen.map((r) => <Melding key={r} type="uitleg" compact>Code rekent de uitvoer niet mee: {r}</Melding>)}
      {signalen.map((s) => <Melding key={`${s.code}:${s.melding}`} type="waarschuwing" compact data-signaal={s.code}>{s.melding}</Melding>)}
      {b.open && zonderLabel.length > 0 && (
        <Melding type="uitleg" compact data-geval-zonder-label>
          Een voorbeeld hoort bij een geval via zijn label. Geef {zonderLabel.map((n) => `geval ${n}`).join(", ")} eerst een
          label in het blok Regel; dan kun je {zonderLabel.length === 1 ? "het" : "ze"} hier kiezen.
        </Melding>
      )}
      {k.length === 0 ? (
        <Leeg klein={weergave === "paneel"}>Nog geen voorbeelden.</Leeg>
      ) : (
        <div {...scrollVlak("Voorbeeldtabel")} className="focus-ring mt-2 overflow-x-auto rounded-md border border-line"
          data-voorbeeld-tabel>
          <table className="min-w-full border-collapse text-sm">
            <caption className="sr-only">Voorbeelden: invoer per variabele, de uitvoer en of die juridisch juist is</caption>
            <thead className="bg-surface">
              <tr>
                <th scope="col" className={KOP}>Variabele</th>
                {k.map((_, i) => (
                  <th key={i} scope="col" className={`${KOP} min-w-[8rem]`} data-voorbeeld-kolom={i + 1}>
                    <span className="flex items-center justify-between gap-2">
                      Voorbeeld {i + 1}
                      {b.open && (
                        <Button type="button" size="sm" variant="secondary" aria-label={`Voorbeeld ${i + 1} verwijderen`}
                          onClick={() => b.zet(verwijderKolom(b.concept, i))} data-voorbeeld-verwijder={i + 1}>Verwijderen</Button>
                      )}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {gevallen.length > 0 && (
                <tr data-rij="geval">
                  <th scope="row" className={KOP}>geval</th>
                  {k.map((x, i) => (
                    <td key={i} className={CEL}>
                      {b.open ? (
                        <Select aria-label={`Geval, voorbeeld ${i + 1}`} value={x.voorbeeld.geval}
                          onChange={(e) => b.zet(zetVeld(b.concept, i, "geval", e.target.value))}>
                          <option value="">–</option>
                          {gevallen.map((g, n) => <option key={n} value={g.waarde} disabled={!g.kiesbaar}>{g.label}</option>)}
                        </Select>
                      ) : (x.voorbeeld.geval || "–")}
                    </td>
                  ))}
                </tr>
              )}
              {rijen.map((r) => (
                <tr key={r.begrip_id} data-rij="invoer" data-begrip={r.begrip_id}>
                  <th scope="row" className={KOP}>
                    <BegripNaam regel={regel} rij={r} onNaarBegrip={onNaarBegrip} />
                    {r.soort === "parameter" && <span className="block text-xs font-normal text-muted">parameter</span>}
                    {r.soort === "los" && <span className="block text-xs font-normal text-muted">niet meer in de regel</span>}
                  </th>
                  {k.map((x, i) => (
                    <td key={i} className={CEL}>
                      {b.open ? (
                        <WaardeVeld label={`${r.naam}, voorbeeld ${i + 1}`} bereik={r.bereik} waarde={waardeVan(x.voorbeeld, r.begrip_id)}
                          onKeyDown={b.toetsen(true)} onWaarde={(w) => b.zet(zetWaarde(b.concept, i, r.begrip_id, w))} />
                      ) : <Waarde tekst={toonWaarde(waardeVan(x.voorbeeld, r.begrip_id), r.bereik)} />}
                    </td>
                  ))}
                </tr>
              ))}
              <tr data-rij="uitvoer">
                <th scope="row" className={KOP}>
                  {regel.relaties.uitvoer
                    ? <BegripNaam regel={regel} rij={{ begrip_id: regel.relaties.uitvoer.id, naam: regel.relaties.uitvoer.naam, soort: "invoer", bereik: uitvoerBereik }}
                      onNaarBegrip={onNaarBegrip} />
                    : "uitvoer"}
                  <span className="block text-xs font-normal text-muted">uitvoer (voorspelling)</span>
                </th>
                {k.map((x, i) => (
                  <td key={i} className={CEL}>
                    {b.open ? (
                      <WaardeVeld label={`Uitvoer, voorbeeld ${i + 1}`} bereik={uitvoerBereik} waarde={x.voorbeeld.uitvoer}
                        onKeyDown={b.toetsen(true)} onWaarde={(w) => b.zet(zetVeld(b.concept, i, "uitvoer", w))} />
                    ) : <Uitvoer regel={regel} nr={i + 1} v={x.voorbeeld} />}
                  </td>
                ))}
              </tr>
              {b.open ? (
                <tr data-rij="toelichting">
                  <th scope="row" className={KOP}>toelichting</th>
                  {k.map((x, i) => (
                    <td key={i} className={CEL}>
                      <AutoTextarea rows={1} className="w-full" aria-label={`Toelichting, voorbeeld ${i + 1}`} value={x.voorbeeld.toelichting}
                        onKeyDown={b.toetsen(false)} onChange={(e) => b.zet(zetVeld(b.concept, i, "toelichting", e.target.value))} />
                    </td>
                  ))}
                </tr>
              ) : (
                <tr data-rij="oordeel">
                  <th scope="row" className={KOP}>juridisch juist?</th>
                  {k.map((x, i) => (
                    <td key={i} className={CEL} data-voorbeeld-oordeel-cel={x.voorbeeld.oordeel}>
                      <Oordeel nr={i + 1} v={x.voorbeeld} alleenLezen={alleenLezen} bezig={bezig === i + 1}
                        punt={punten[i + 1]} onOordeel={oordeel} onOpenPunt={openPunt} />
                    </td>
                  ))}
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {!b.open && voetnoten.length > 0 && (
        <ol className="mt-2 space-y-0.5 text-sm text-muted" aria-label="Toelichting per voorbeeld" data-voetnoten>
          {voetnoten.map((n) => (
            <li key={n.nr} className="whitespace-pre-line [overflow-wrap:anywhere]"><span className="font-medium text-ink">{n.nr}.</span> {n.tekst}</li>
          ))}
        </ol>
      )}
      {fout && <Melding type="fout" compact>{fout}</Melding>}
      {b.open && (
        <>
          <ButtonRow className="mt-2">
            <Button type="button" size="sm" variant="secondary" disabled={b.concept.length >= MAX_VOORBEELDEN}
              onClick={() => b.zet(voegKolomToe(b.concept))} data-voorbeeld-toevoegen>Voorbeeld toevoegen</Button>
          </ButtonRow>
          <p className="mt-1 text-xs text-muted">Kies <em>{ONBEKEND}</em> als een waarde niet bekend is; een waarde buiten het bereik mag. Een gewijzigd voorbeeld krijgt weer het oordeel open.</p>
          <BewerkVoet conflict={b.conflict} onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig} gewijzigd={b.magOpslaan} fout={b.fout} />
        </>
      )}
      {!b.open && vanLex}
    </ObjectBlok>
  );
}

function toelichtingTekst(n: number, zonderJa: string[], meerGevallen: boolean): string {
  if (!n) return "Per voorbeeld de invoer, de uitvoer en of die juridisch juist is.";
  if (!zonderJa.length) return "Elk geval heeft een voorbeeld dat juridisch juist is.";
  if (!meerGevallen) return "Nog geen voorbeeld is juridisch juist bevonden.";
  return `Nog zonder juist voorbeeld: ${zonderJa.join(", ")}.`;
}

function BegripNaam({ regel, rij, onNaarBegrip }: {
  regel: VoorbeeldRegel; rij: InvoerRij; onNaarBegrip?: (id: string) => void;
}) {
  if (rij.soort === "los") return <>{rij.naam}</>;
  const rel = regel.relaties;
  const kort = [rel.uitvoer, ...rel.invoer, ...rel.parameters].find((b) => b?.id === rij.begrip_id);
  const begrip = { id: rij.begrip_id, naam: rij.naam, status: kort?.status, waardebereik: (kort?.waardebereik ?? rij.bereik) as Waardebereik | null };
  return <BegripVerwijzing werkgebiedId={regel.werkgebied_id} begrip={begrip} regelId={regel.id} onKies={onNaarBegrip} />;
}

/** Het invoerveld van één cel, naar de soort van het waardebereik (`veldVoor`): een keuze WAAR/ONWAAR, een datum, een
 *  tijdstip, een getal met de eenheid erbij, of tekst (bij een opsomming met de waarden als keuzelijst, maar vrij, want
 *  een waarde buiten het bereik mag). *Onbekend* kan altijd: in de keuze als optie, anders met het vinkje eronder. */
function WaardeVeld({ label, bereik, waarde, onWaarde, onKeyDown }: {
  label: string; bereik: VoorbeeldBereik | null; waarde: string; onWaarde: (w: string) => void;
  onKeyDown: (e: React.KeyboardEvent) => void;
}) {
  const lijstId = useId();
  const veld = veldVoor(bereik);
  const onbekend = waarde.trim().toLowerCase() === ONBEKEND;
  if (veld.soort === "keuze") {
    return (
      <Select aria-label={label} value={onbekend ? ONBEKEND : waarde.toUpperCase()} onChange={(e) => onWaarde(e.target.value)}
        data-veld="keuze">
        <option value="">–</option>
        {veld.opties.map((o) => <option key={o} value={o}>{o}</option>)}
        <option value={ONBEKEND}>{ONBEKEND}</option>
      </Select>
    );
  }
  const type = veld.soort === "datum" ? "date" : veld.soort === "tijdstip" ? "datetime-local" : veld.soort === "getal" ? "number" : "text";
  const suggesties = veld.soort === "tekst" ? veld.suggesties : [];
  return (
    <span className="flex flex-col gap-1">
      <span className="flex items-center gap-1.5">
        <Input aria-label={label} type={type} value={onbekend ? "" : waarde} disabled={onbekend} onKeyDown={onKeyDown}
          step={veld.soort === "getal" ? veld.stap : undefined} list={suggesties.length ? lijstId : undefined}
          onChange={(e) => onWaarde(e.target.value)} data-veld={veld.soort} />
        {veld.soort === "getal" && veld.eenheid && <span className="shrink-0 text-xs text-muted">{veld.eenheid}</span>}
      </span>
      {suggesties.length > 0 && <datalist id={lijstId}>{suggesties.map((o) => <option key={o} value={o} />)}</datalist>}
      <label className="inline-flex min-h-[24px] items-center gap-1.5 text-xs text-muted coarse:min-h-[44px]">
        <input type="checkbox" checked={onbekend} onChange={(e) => onWaarde(e.target.checked ? ONBEKEND : "")}
          aria-label={`${label}: onbekend`} />
        onbekend
      </label>
    </span>
  );
}

function Waarde({ tekst }: { tekst: string }) {
  if (!tekst) return <span className="text-muted">–</span>;
  if (tekst.trim().toLowerCase() === ONBEKEND) return <em className="text-muted">{ONBEKEND}</em>;
  return <span className="[overflow-wrap:anywhere]">{tekst}</span>;
}

/** De ingevulde uitvoer, met daaronder wat code voorspelt; wijkt dat af, dan een gele markering. */
function Uitvoer({ regel, nr, v }: { regel: VoorbeeldRegel; nr: number; v: RegelVoorbeeld }) {
  const p = voorspellingVan(regel, nr);
  const af = wijktAf(v, p);
  const tekst = voorspellingTekst(p);
  return (
    <span className="flex flex-col items-start gap-1" data-afwijking={af || undefined}>
      <Waarde tekst={toonWaarde(v.uitvoer, regel.relaties.uitvoer?.waardebereik)} />
      {tekst && <span className="text-xs text-muted" data-voorspelling={tekst}>code: {tekst}</span>}
      {af && <StatusLabel klein toon="geel" uitleg="Wat code uitrekent, verschilt van de ingevulde uitvoer.">wijkt af</StatusLabel>}
    </span>
  );
}

function Oordeel({ nr, v, alleenLezen, bezig, punt, onOordeel, onOpenPunt }: {
  nr: number; v: RegelVoorbeeld; alleenLezen: boolean; bezig: boolean; punt?: "bezig" | "gemaakt";
  onOordeel: (nr: number, o: RegelVoorbeeldOordeel) => Promise<void>;
  onOpenPunt: (nr: number, v: RegelVoorbeeld) => Promise<void>;
}) {
  return (
    <span className="flex flex-col items-start gap-1.5">
      <StatusLabel klein toon={OORDEEL_TOON[v.oordeel]} data-oordeel={v.oordeel}>{OORDEEL_LABEL[v.oordeel]}</StatusLabel>
      {!alleenLezen && v.oordeel === "open" && (
        <span className="flex flex-col gap-1">
          <BeslisKnop soort="akkoord" tekst="Ja" vraag="Juist?" label={`Voorbeeld ${nr} is juridisch juist`} disabled={bezig}
            onBevestig={() => onOordeel(nr, "ja")} />
          <BeslisKnop soort="verwijderen" tekst="Nee" vraag="Niet juist?" label={`Voorbeeld ${nr} is juridisch niet juist`}
            disabled={bezig} onBevestig={() => onOordeel(nr, "nee")} />
        </span>
      )}
      {!alleenLezen && v.oordeel !== "open" && (
        <Button type="button" size="sm" variant="secondary" disabled={bezig} onClick={() => void onOordeel(nr, "open")}
          aria-label={`Voorbeeld ${nr} terug naar open`}>Terug naar open</Button>
      )}
      {!alleenLezen && v.oordeel === "nee" && (punt === "gemaakt"
        ? <span className="text-xs text-muted" role="status">Open punt gemaakt</span>
        : (
          <Button type="button" size="sm" variant="secondary" disabled={punt === "bezig"} onClick={() => void onOpenPunt(nr, v)}
            aria-label={`Open punt maken bij voorbeeld ${nr}`} data-open-punt-maken={nr}>
            {punt === "bezig" ? "Bezig…" : "Open punt maken"}
          </Button>
        ))}
    </span>
  );
}
