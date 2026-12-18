"use client";

// De kenmerken van een begrip (plan lessen Termijnen-bibliotheek, V2 en V4): de klasse, het waardebereik en de eigenaar.
// De klasse rekent de api uit de dragende passages; de analist kan afwijken, altijd met een reden. Het waardebereik is
// optioneel: zonder is een voorbeeld niet te toetsen en een regel niet te bouwen. Fase 3a (G6) voegt toe: *kenmerk van*
// (met het voorstel uit een markeringrelatie, alleen overnemen of afwijzen), de interpretatiebronnen naast de wettekst en
// de stempel *gevalideerd* (`ValiderenBlok`, in de beoordeling).

import { useSession } from "next-auth/react";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { LeegWaarde } from "@/components/ui/Leeg";
import { Lijst, LijstRij, Regel, Regels, Voorstel } from "@/components/ui/Lijst";
import { KnopHelften } from "@/components/ui/Pagina";
import { BegripBlok, type BegripWeergaveVorm } from "@/components/werkgebieden/BegripBlok";
import {
  geldigheidZin, gevalideerdZin, grensHint, interpretatiebronUit, interpretatiebronZin, INTERPRETATIE_SOORT_LABEL,
  kanValiderenZin, klasseZin, regels, SOORTEN_MET_DECIMALEN, SOORTEN_MET_EENHEID, SOORTEN_MET_GRENZEN, VINDPLAATS_HINT,
  vraagtWaardebereik, waardebereikUit, waardebereikZin, WAARDE_SOORT_LABEL,
} from "@/lib/begrippen";
import { JAS_KLASSEN } from "@/lib/jas";
import type { BegripStand } from "@/lib/useBegrip";
import {
  INTERPRETATIE_SOORTEN, WAARDE_SOORTEN, type Begrip, type BegripInhoud, type Interpretatiebron, type WaardeSoort,
} from "@/lib/types";

export function KenmerkenBlok({ stand, begrip, weergave, bewerkbaar, onOnbewaard, vanLex, vanLexWaarde }: {
  stand: BegripStand;
  begrip: Begrip;
  weergave: BegripWeergaveVorm;
  bewerkbaar: boolean;
  onOnbewaard: (onbewaard: boolean) => void;
  /** De voorstellen van Lex voor een interpretatiebron (G12, kaartactie `interpretatie`), uit `BegripInhoud`. */
  vanLex?: ReactNode;
  /** De voorstellen van Lex voor het waardebereik (kaartactie `waardebereik`), onder de kenmerken. */
  vanLexWaarde?: ReactNode;
}) {
  const i = begrip.inhoud;
  const [open, setOpen] = useState({ kenmerken: false, bronnen: false });
  const meldKenmerken = useCallback((o: boolean) => setOpen((s) => ({ ...s, kenmerken: o })), []);
  const meldBronnen = useCallback((o: boolean) => setOpen((s) => ({ ...s, bronnen: o })), []);
  useEffect(() => { onOnbewaard(open.kenmerken || open.bronnen); }, [open, onOnbewaard]);
  const b = useBewerken({
    begin: kenmerkenVan(i), onOnbewaard: meldKenmerken,
    opslaan: (c) => stand.muteer((r) => stand.api.wijzig(r, {
      ...i, eigenaar: c.eigenaar.trim(), waardebereik: waardebereikUit(c), geldig_vanaf: c.geldig_vanaf, geldig_tot: c.geldig_tot,
      klasse_keuze: c.klasse ? { klasse: c.klasse, reden: c.reden.trim() } : null, kenmerk_van: c.kenmerk_van,
    } as BegripInhoud), { gelukt: "Opgeslagen." }),
    kan: (c) => { const f = kenmerkenFouten(c); return !f.zonderWaarden && !f.omgekeerd; },
  });
  // Andere begrippen om *kenmerk van* uit te kiezen: die van het werkgebied, niet zichzelf en niet vervangen.
  const andere = (stand.lijst?.begrippen ?? []).filter((x) => x.id !== begrip.id && x.status !== "vervangen")
    .map((x) => ({ id: x.id, naam: x.inhoud.naam }));
  if (begrip.kenmerk_van && !andere.some((x) => x.id === begrip.kenmerk_van!.begrip_id)) {
    andere.unshift({ id: begrip.kenmerk_van.begrip_id, naam: begrip.kenmerk_van.naam });
  }

  return (
    <>
      <BegripBlok weergave={weergave} titel="Kenmerken" data-blok="kenmerken"
        toelichting="Wat voor begrip het is en welke waarde het heeft."
        acties={bewerkbaar && !b.open && <BewerkKnop wat="Kenmerken" onClick={b.start} />}>
        {b.open ? <KenmerkenFormulier b={b} begrip={begrip} andere={andere} />
          : <KenmerkenLezen stand={stand} begrip={begrip} bewerkbaar={bewerkbaar} />}
        {!b.open && vanLexWaarde}
      </BegripBlok>
      <InterpretatieBlok stand={stand} begrip={begrip} weergave={weergave} bewerkbaar={bewerkbaar} onOnbewaard={meldBronnen}
        vanLex={vanLex} />
    </>
  );
}

/** De velden van de kenmerken zoals het formulier ze bewerkt. */
function kenmerkenVan(i: BegripInhoud) {
  const w = i.waardebereik ?? null;
  return {
    klasse: i.klasse_keuze?.klasse ?? "", reden: i.klasse_keuze?.reden ?? "", eigenaar: i.eigenaar ?? "",
    geldig_vanaf: i.geldig_vanaf ?? "", geldig_tot: i.geldig_tot ?? "",
    soort: w?.soort ?? "", eenheid: w?.eenheid ?? "", decimalen: w?.decimalen != null ? String(w.decimalen) : "",
    minimum: w?.minimum ?? "", maximum: w?.maximum ?? "", waarden: regels(w?.waarden ?? []), toelichting: w?.toelichting ?? "",
    kenmerk_van: i.kenmerk_van ?? "",
  };
}

type Kenmerken = ReturnType<typeof kenmerkenVan>;

/** Wat opslaan tegenhoudt: een opsomming zonder waarden, een geldigheid die omkeert. De reden bij een andere klasse is optioneel. */
function kenmerkenFouten(c: Kenmerken) {
  return {
    zonderWaarden: c.soort === "opsomming" && !c.waarden.trim(),
    omgekeerd: !!c.geldig_vanaf && !!c.geldig_tot && c.geldig_tot < c.geldig_vanaf,
  };
}

function KenmerkenFormulier({ b, begrip, andere }: {
  b: ReturnType<typeof useBewerken<Kenmerken>>;
  begrip: Begrip;
  andere: { id: string; naam: string }[];
}) {
  const c = b.concept;
  const zet = (v: Partial<Kenmerken>) => b.zet({ ...c, ...v });
  const { omgekeerd } = kenmerkenFouten(c);
  const soort = c.soort as WaardeSoort;
  const metEenheid = SOORTEN_MET_EENHEID.includes(soort);
  const metDecimalen = SOORTEN_MET_DECIMALEN.includes(soort);
  const metGrenzen = SOORTEN_MET_GRENZEN.includes(soort);
  return (
        <div className="space-y-4" role="group" aria-label="Kenmerken bewerken" onKeyDown={b.toetsen(false)}>
          <Field label="Klasse" hint={begrip.klasse?.afgeleid ? `uit de passages: ${begrip.klasse.afgeleid}` : "nog geen passage"}>
            <Select value={c.klasse} onChange={(e) => zet({ klasse: e.target.value })}>
              <option value="">Zoals de passages zeggen</option>
              {JAS_KLASSEN.map((kl) => <option key={kl} value={kl}>{kl}</option>)}
            </Select>
          </Field>
          {c.klasse && c.klasse !== begrip.klasse?.afgeleid && (
            <Field label="Reden (optioneel)">
              <AutoTextarea value={c.reden} onChange={(e) => zet({ reden: e.target.value })} rows={2} maxLength={2000} />
            </Field>
          )}
          <Field label="Soort waarde" hint="leeg als het begrip geen waarde heeft (een partij, een object)">
            <Select value={c.soort} onChange={(e) => zet({ soort: e.target.value })}>
              <option value="">Geen</option>
              {WAARDE_SOORTEN.map((s) => <option key={s} value={s}>{WAARDE_SOORT_LABEL[s]}</option>)}
            </Select>
          </Field>
          {(metEenheid || metDecimalen || metGrenzen) && (
            <div className="space-y-4">
              {metEenheid && <Field label="Eenheid" hint="euro, dagen, maanden"><Input value={c.eenheid} onChange={(e) => zet({ eenheid: e.target.value })} maxLength={80} /></Field>}
              {metDecimalen && (
                <Field label="Decimalen"><Input inputMode="numeric" value={c.decimalen} onChange={(e) => zet({ decimalen: e.target.value.replace(/\D/g, "") })} maxLength={2} /></Field>
              )}
              {metGrenzen && <>
                <Field label="Vanaf" hint={grensHint(c.soort)}><Input value={c.minimum} onChange={(e) => zet({ minimum: e.target.value })} maxLength={40} /></Field>
                <Field label="Tot en met" hint={grensHint(c.soort)}><Input value={c.maximum} onChange={(e) => zet({ maximum: e.target.value })} maxLength={40} /></Field>
              </>}
            </div>
          )}
          {c.soort === "opsomming" && (
            <Field label="Toegestane waarden" hint="één per regel" required>
              <AutoTextarea value={c.waarden} onChange={(e) => zet({ waarden: e.target.value })} rows={3} />
            </Field>
          )}
          {c.soort && (
            <Field label="Toelichting bij de waarde" hint="bijvoorbeeld hoe er wordt afgerond">
              <Input value={c.toelichting} onChange={(e) => zet({ toelichting: e.target.value })} maxLength={1000} />
            </Field>
          )}
          <Field label="Geldig vanaf" hint="per wanneer deze betekenis geldt; leeg als dat niet vastligt">
            <Input type="date" value={c.geldig_vanaf} onChange={(e) => zet({ geldig_vanaf: e.target.value })} />
          </Field>
          <Field label="Geldig tot en met" hint="leeg zolang er geen einddatum is">
            <Input type="date" value={c.geldig_tot} onChange={(e) => zet({ geldig_tot: e.target.value })} />
          </Field>
          <Field label="Eigenaar" hint="wie het begrip beheert">
            <Input value={c.eigenaar} onChange={(e) => zet({ eigenaar: e.target.value })} maxLength={200} />
          </Field>
          <Field label="Kenmerk van" hint="het begrip waarvan dit een eigenschap is (de leeftijd van een kind); leeg als het geen kenmerk is">
            <Select value={c.kenmerk_van} onChange={(e) => zet({ kenmerk_van: e.target.value })} data-veld="kenmerk-van">
              <option value="">Geen</option>
              {andere.map((x) => <option key={x.id} value={x.id}>{x.naam}</option>)}
            </Select>
          </Field>
          <BewerkVoet onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig}
            gewijzigd={b.magOpslaan}
            fout={b.fout ?? (omgekeerd ? "Geldig tot ligt vóór geldig vanaf." : undefined)} />
        </div>
  );
}

function KenmerkenLezen({ stand, begrip, bewerkbaar }: { stand: BegripStand; begrip: Begrip; bewerkbaar: boolean }) {
  const i = begrip.inhoud;
  const voorstellen = begrip.kenmerk_van_voorstellen ?? [];
  const w = i.waardebereik ?? null;
  const k = klasseZin(begrip.klasse);
  const geldig = geldigheidZin(i);
  return (
        <Regels data-begrip-kenmerken>
          <Regel naam="Klasse">
            {k.klasse ? <>{k.klasse}{k.herkomst && <span className="text-muted"> · {k.herkomst}</span>}
              {i.klasse_keuze?.reden && <span className="block text-xs text-muted">{i.klasse_keuze.reden}</span>}</>
              : <LeegWaarde>Nog geen passage.</LeegWaarde>}
          </Regel>
          {/* Alleen een variabele of parameter heeft een waardebereik; staat er toch een, dan blijft het zichtbaar. */}
          {(w || vraagtWaardebereik(begrip.klasse)) && (
            <Regel naam="Waarde">
              {w ? waardebereikZin(w) : <LeegWaarde>Nog geen waardebereik.</LeegWaarde>}
            </Regel>
          )}
          {geldig && <Regel naam="Geldig">{geldig}</Regel>}
          {i.eigenaar && <Regel naam="Eigenaar">{i.eigenaar}</Regel>}
          {begrip.kenmerk_van && <Regel naam="Kenmerk van"><span data-kenmerk-van>{begrip.kenmerk_van.naam}</span></Regel>}
          {bewerkbaar && voorstellen.length > 0 && (
            <ul aria-label="Voorstellen voor kenmerk van" className="divide-y divide-line">
              {voorstellen.map((v) => (
                <Voorstel key={v.begrip_id} data-kenmerk-voorstel={v.begrip_id}
                  titel={<>Kenmerk van <strong>{v.naam}</strong>: een passage van dit begrip is in de annotatie een kenmerk van een passage van {v.naam}.</>}
                  acties={<>
                    <Button variant="akkoord" size="sm" className="w-full sm:w-auto" disabled={stand.bezig}
                      onClick={() => void stand.muteer((r) => stand.api.wijzig(r, { ...i, kenmerk_van: v.begrip_id }),
                        { gelukt: "Overgenomen; dat is een nieuwe revisie." })}>Overnemen</Button>
                    <Button size="sm" variant="afwijzen" className="w-full sm:w-auto" disabled={stand.bezig}
                      onClick={() => void stand.muteer((r) => stand.api.wijzig(r, {
                        ...i, kenmerk_van_afgewezen: [...(i.kenmerk_van_afgewezen ?? []), v.begrip_id],
                      }), { gelukt: "Afgewezen; Lex stelt dit niet opnieuw voor." })}>Afwijzen</Button>
                  </>} />
              ))}
            </ul>
          )}
        </Regels>
  );
}

// --- Interpretatiebronnen -----------------------------------------------------------------------------------------------

interface BronRegel { soort: string; vindplaats: string; duiding: string; instantie: string; onherroepelijk: string }

const LEGE_BRON: BronRegel = { soort: "jurisprudentie", vindplaats: "", duiding: "", instantie: "", onherroepelijk: "" };

function bronRegel(ib: Interpretatiebron): BronRegel {
  return { soort: ib.soort, vindplaats: ib.vindplaats, duiding: ib.duiding ?? "", instantie: ib.instantie ?? "",
    onherroepelijk: ib.onherroepelijk ?? "" };
}

/** Bronnen naast de wettekst die de betekenis mee bepalen (wetsgeschiedenis, jurisprudentie, beleid, literatuur). */
function InterpretatieBlok({ stand, begrip, weergave, bewerkbaar, onOnbewaard, vanLex }: {
  stand: BegripStand;
  begrip: Begrip;
  weergave: BegripWeergaveVorm;
  bewerkbaar: boolean;
  onOnbewaard: (onbewaard: boolean) => void;
  vanLex?: ReactNode;
}) {
  const i = begrip.inhoud;
  const bronnen = i.interpretatiebronnen ?? [];
  const b = useBewerken<BronRegel[]>({
    begin: bronnen.map(bronRegel), onOnbewaard,
    opslaan: (rijen) => stand.muteer((r) => stand.api.wijzig(r, {
      ...i, interpretatiebronnen: rijen.filter((x) => x.vindplaats.trim()).map(interpretatiebronUit),
    }), { gelukt: "Opgeslagen." }),
    kan: (rijen) => rijen.every((x) => x.vindplaats.trim()),
  });
  return (
    <BegripBlok weergave={weergave} titel="Interpretatiebronnen" telling={bronnen.length || undefined} data-blok="interpretatiebronnen"
      toelichting="Bronnen naast de wettekst die de betekenis mee bepalen."
      acties={bewerkbaar && !b.open && <BewerkKnop wat="Interpretatiebronnen" onClick={b.start} />}>
      {b.open ? <InterpretatieFormulier b={b} /> : bronnen.length === 0 ? <LeegWaarde>Nog geen interpretatiebron.</LeegWaarde> : (
        <Lijst label="Interpretatiebronnen" data-interpretatiebronnen>
          {bronnen.map((ib, n) => (
            <LijstRij key={`${ib.vindplaats}-${n}`} titel={interpretatiebronZin(ib)} meta={ib.duiding} />
          ))}
        </Lijst>
      )}
      {!b.open && vanLex}
    </BegripBlok>
  );
}

function InterpretatieFormulier({ b }: { b: ReturnType<typeof useBewerken<BronRegel[]>> }) {
  const rijen = b.concept;
  const zet = (n: number, v: Partial<BronRegel>) => b.zet(rijen.map((x, k) => (k === n ? { ...x, ...v } : x)));
  return (
    <div className="space-y-4" role="group" aria-label="Interpretatiebronnen bewerken" onKeyDown={b.toetsen(false)}>
      {rijen.length === 0 && <p><LeegWaarde>Nog geen interpretatiebron.</LeegWaarde></p>}
      {rijen.map((x, n) => (
        <fieldset key={n} className="space-y-3 border-b border-line pb-4" data-interpretatiebron-rij={n}>
          <legend className="sr-only">Interpretatiebron {n + 1}</legend>
          <Field label="Soort">
            <Select value={x.soort} onChange={(e) => zet(n, { soort: e.target.value })}>
              {INTERPRETATIE_SOORTEN.map((s) => <option key={s} value={s}>{INTERPRETATIE_SOORT_LABEL[s]}</option>)}
            </Select>
          </Field>
          <Field label="Vindplaats" hint={VINDPLAATS_HINT[x.soort as keyof typeof VINDPLAATS_HINT]} required>
            <Input value={x.vindplaats} onChange={(e) => zet(n, { vindplaats: e.target.value })} maxLength={300} />
          </Field>
          {x.soort === "jurisprudentie" && (
            <>
              <Field label="Instantie" hint="Hoge Raad, Raad van State, een rechtbank">
                <Input value={x.instantie} onChange={(e) => zet(n, { instantie: e.target.value })} maxLength={200} />
              </Field>
              <Field label="Onherroepelijk">
                <Select value={x.onherroepelijk} onChange={(e) => zet(n, { onherroepelijk: e.target.value })}>
                  <option value="">Niet ingevuld</option>
                  <option value="ja">Ja</option>
                  <option value="nee">Nee</option>
                  <option value="onbekend">Onbekend</option>
                </Select>
              </Field>
            </>
          )}
          <Field label="Duiding" hint="wat deze bron over de betekenis zegt, in eigen woorden">
            <AutoTextarea value={x.duiding} onChange={(e) => zet(n, { duiding: e.target.value })} rows={2} maxLength={1000} />
          </Field>
          <BeslisKnop soort="verwijderen" label={`Interpretatiebron ${n + 1} verwijderen`}
            onBevestig={() => b.zet(rijen.filter((_, k) => k !== n))} />
        </fieldset>
      ))}
      <Button size="sm" variant="secondary" className="w-full sm:w-auto" onClick={() => b.zet([...rijen, { ...LEGE_BRON }])}>
        Interpretatiebron toevoegen
      </Button>
      <BewerkVoet onAnnuleer={b.annuleer} onOpslaan={() => void b.slaOp()} bezig={b.bezig}
        gewijzigd={b.magOpslaan} fout={b.fout ?? undefined} />
    </div>
  );
}

// --- Valideren (G6, K1/K2) ----------------------------------------------------------------------------------------------

/** De stempel *gevalideerd* op een geaccordeerd begrip: tonen wat er is, of met de hand valideren. Wie valideert is de
 *  ingelogde gebruiker (de api zet hem; hier alleen getoond), de toelichting is optioneel; geen keuze tussen naspeling
 *  en review (besluit gebruiker 17 dec 2026). Een naspeling die het kan, staat er als signaal boven. Een volgende revisie
 *  wist de stempel (api); *Heropenen* blijft altijd mogelijk. */
/** `naast`: de knop die naast *Valideren* staat (*Heropenen*), als twee gelijke helften (`KnopHelften`). */
export function ValiderenBlok({ stand, begrip, naast }: { stand: BegripStand; begrip: Begrip; naast?: ReactNode }) {
  const mogelijk = begrip.validatie_mogelijk ?? [];
  const { data: sessie } = useSession();
  const [open, setOpen] = useState(false);
  const [toelichting, setToelichting] = useState("");
  const [bezig, setBezig] = useState(false);
  if (begrip.status !== "geaccordeerd") return null;
  if (begrip.validatie) {
    return (<>
      <p className="text-ink" data-validatie>{gevalideerdZin(begrip.validatie)}</p>
      {begrip.validatie.toelichting && <p className="text-sm text-ink" data-validatie-toelichting>{begrip.validatie.toelichting}</p>}
      {naast && <KnopHelften>{naast}</KnopHelften>}
    </>);
  }

  async function valideer() {
    setBezig(true);
    const gelukt = await stand.muteer((r) => stand.api.valideer(r, toelichting.trim()), { gelukt: "Gevalideerd." });
    setBezig(false);
    if (gelukt !== false) setOpen(false);
  }
  const wie = sessie?.user?.userid;

  return (
    <div className="space-y-2" data-valideren>
      {mogelijk[0] && <p className="text-xs text-ink" data-kan-valideren>{kanValiderenZin(mogelijk[0])}</p>}
      {!open ? (
        <KnopHelften>
          <Button size="sm" variant="akkoord" onClick={() => { setToelichting(""); setOpen(true); }}>Valideren</Button>
          {naast}
        </KnopHelften>
      ) : (
        // Zolang het formulier open is, staat *Heropenen* er niet los onder (besluit gebruiker 17 dec 2026).
        <div role="group" aria-label="Valideren" className="space-y-3 rounded-kaart border border-line p-3">
          <Field label="Toelichting" hint="optioneel">
            <AutoTextarea value={toelichting} onChange={(e) => setToelichting(e.target.value)} rows={2} maxLength={2000} />
          </Field>
          {wie && <p className="text-xs text-muted" data-valideert-als>Je valideert als {wie}.</p>}
          <BewerkVoet onAnnuleer={() => setOpen(false)} onOpslaan={() => void valideer()} bezig={bezig}
            gewijzigd opslaanTekst="Valideren" />
        </div>
      )}
    </div>
  );
}
