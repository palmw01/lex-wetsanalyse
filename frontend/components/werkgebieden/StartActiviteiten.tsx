"use client";

import { AutoTextarea } from "@/components/ui/AutoTextarea";
import { BewerkKnop, BewerkVoet, useBewerken } from "@/components/ui/Bewerkbaar";
import { Field, Input, Select } from "@/components/ui/Field";
import { Lijst, Regel, Regels, StatusLabel, Voorstel } from "@/components/ui/Lijst";
import { Leeg, LeegWaarde } from "@/components/ui/Leeg";
import { Melding } from "@/components/ui/Melding";
import { Kaart } from "@/components/ui/Pagina";
import { Button } from "@/components/ui/Button";
import { DossierWaarde } from "@/components/werkgebieden/DossierWaarde";
import { useWerkgebied } from "@/components/werkgebieden/WerkgebiedProject";
import { wijzigWerkgebied } from "@/lib/api";
import { artefactPad } from "@/lib/werkgebiedPaden";
import { ACTIVITEITEN, afwijkingen } from "@/lib/jasStartactiviteiten";
import {
  AANLEIDINGEN, DOELEN, TYPOLOGIEEN, advies as adviesVan, aanleidingLabel, beginset, doelLabels, eigenToelichting,
  perHoofdactiviteit, stand, startConceptVan, typologieLabel, wijzigingVan, type StartConcept,
} from "@/lib/startactiviteiten";
import { DOSSIER_HINT } from "@/lib/werkgebied";
import type { ActiviteitenKeuze } from "@/lib/types";

const STAND_LABEL = {
  geen_advies: { toon: "neutraal", tekst: "Geen advies" },
  voorstel: { toon: "geel", tekst: "Voorstel" },
  // Een stand, geen oordeel: overnemen of afwijken is allebei goed, dus neutraal (melding gebruiker 9 dec 2026). Het advies
  // overnemen is de gewone gang: daar staat geen label bij, de gekozen set zegt het al (verzoek gebruiker 9 dec 2026).
  overgenomen: null,
  aangepast: { toon: "neutraal", tekst: "Eigen set" },
} as const;

const naam = (code: string) => {
  const a = ACTIVITEITEN.find((x) => x.code === code);
  return a ? `${a.code} ${a.label}` : code;
};

/** Startactiviteiten a–c van de Leidraad (§2.2, G8), op één plek: a – aanleiding, context en doel (de aanleiding en het
 *  doel uit de vaste lijsten, met de tekst die ze toelicht), b – de projecttypologie, en c – het advies van de methode
 *  bij de aanleiding als voorstel en de set van de jurist. Aanleiding, context en doel staan dus niet ook in de
 *  analyseopdracht: die draagt activiteit 1 (besluit gebruiker 9 dec 2026, overlap eruit). Overnemen of aanpassen doet
 *  de jurist; bij een afwijking van het advies kun je een reden geven. Lex beslist hier niets. Het blok hoort bij het dossier:
 *  daar bewerk je het, zoals overal (`components/ui/Bewerkbaar`) – één *Bewerken* in de kop opent alles samen, en pas
 *  *Opslaan* wijzigt het werkgebied, in één PATCH. Op het overzicht van het werkgebied staat het `alleenLezen`, met
 *  *Dossier* als verwijzing, zoals de analyseopdracht en de deelvragen. */
export function StartActiviteiten({ alleenLezen = false }: { alleenLezen?: boolean }) {
  const { wg, muteer, bezig, meldOnbewaard } = useWerkgebied();
  const code = wg.aanleiding_code || undefined;
  const keuze = wg.activiteiten ?? null;
  const advies = wg.activiteiten_advies ?? adviesVan(code);
  const s = stand(code, keuze);

  const bewaar = (nieuw: ActiviteitenKeuze | null, gelukt: string) =>
    muteer((rev) => wijzigWerkgebied(wg.id, { verwachte_revisie: rev, activiteiten: nieuw }), { gelukt });

  const begin: StartConcept = startConceptVan(wg);
  const doelen = doelLabels(wg.doel_codes);
  // Naast de code alleen wat de analist er zelf bij schreef: de intake zet het label ook in de tekst.
  const aanleidingEigen = eigenToelichting(wg.aanleiding, code ? [aanleidingLabel(code)] : []);
  const doelEigen = eigenToelichting(wg.doel, doelen);
  const bewerk = useBewerken<StartConcept>({
    begin,
    opslaan: (nu) => muteer((rev) => wijzigWerkgebied(wg.id, { verwachte_revisie: rev, ...wijzigingVan(begin, nu, keuze) }),
      { gelukt: "De startactiviteiten zijn opgeslagen." }),
    onOnbewaard: meldOnbewaard("startactiviteiten"),
  });
  const concept = bewerk.concept;
  const conceptCode = concept.aanleiding || undefined;
  const conceptAdvies = adviesVan(conceptCode);
  const set = concept.set;
  const conceptAf = set ? afwijkingen(set.gekozen, conceptCode) : [];
  const zetSet = (nieuw: ActiviteitenKeuze) => bewerk.zet({ ...concept, set: nieuw });
  const vink = (c: string, aan: boolean) => set && zetSet({
    ...set, gekozen: aan ? [...set.gekozen, c] : set.gekozen.filter((x) => x !== c),
  });
  /** *Aanpassen* bij het advies en *stel zelf een set samen*: het formulier open, met de set erin. */
  const startMetSet = () => {
    bewerk.start();
    bewerk.zet({ ...begin, set: { gekozen: beginset(code, keuze), redenen: keuze?.redenen ?? {} } });
  };

  return (
    <Kaart titel="Startactiviteiten" data-kaart="startactiviteiten"
      meer={alleenLezen ? { href: artefactPad(wg.id, "dossier"), label: "Dossier" } : undefined}
      acties={<>
        {STAND_LABEL[s] && <StatusLabel toon={STAND_LABEL[s].toon}>{STAND_LABEL[s].tekst}</StatusLabel>}
        {!alleenLezen && !bewerk.open && <BewerkKnop wat="Startactiviteiten" onClick={bewerk.start} />}
      </>}>
      {!bewerk.open && (
        <Regels className="text-sm">
          <Regel naam="Aanleiding" data-startactiviteiten-aanleiding data-dossier-veld="aanleiding">
            {code || (wg.aanleiding ?? "").trim() ? (
              <>
                {code && <span className="block font-medium">{aanleidingLabel(code)}</span>}
                {aanleidingEigen && <span className={`block ${code ? "mt-1" : ""}`}><DossierWaarde wg={{ ...wg, aanleiding: aanleidingEigen }} veld="aanleiding" /></span>}
              </>
            ) : <LeegWaarde>Nog niet gekozen.</LeegWaarde>}
          </Regel>
          <Regel naam="Context" data-dossier-veld="context">
            {(wg.context ?? "").trim() ? <DossierWaarde wg={wg} veld="context" /> : <LeegWaarde>Nog niet ingevuld.</LeegWaarde>}
          </Regel>
          <Regel naam="Doel" data-dossier-veld="doel">
            {doelen.length > 0 || (wg.doel ?? "").trim() ? (
              <>
                {doelen.length > 0 && (
                  // Gewone tekst, zoals de context: een doel is een gegeven, geen stand (verzoek gebruiker 9 dec 2026).
                  <ul aria-label="Gekozen doelen" data-doel-codes>
                    {doelen.map((d) => <li key={d}>{d}</li>)}
                  </ul>
                )}
                {doelEigen && <span className={`block ${doelen.length ? "mt-1.5" : ""}`}><DossierWaarde wg={{ ...wg, doel: doelEigen }} veld="doel" /></span>}
              </>
            ) : <LeegWaarde>Nog niet ingevuld.</LeegWaarde>}
          </Regel>
          <Regel naam="Projecttypologie" data-startactiviteiten-typologie>
            {typologieLabel(wg.typologie) || <LeegWaarde>Nog niet gekozen.</LeegWaarde>}
          </Regel>
        </Regels>
      )}

      {/* Het open punt gaat over de afleiding van het advies en helpt bij het kiezen; na de keuze is het ruis. */}
      {!bewerk.open && s === "voorstel" && advies?.open_punt && <Melding type="uitleg" compact className="mt-3">{advies.open_punt}</Melding>}

      {!bewerk.open && s === "voorstel" && advies && (
        <Lijst label="Advies" className="mt-3">
          <Voorstel data-startactiviteiten-advies
            titel={<>Bij &ldquo;{aanleidingLabel(code)}&rdquo; raadt de methode deze activiteiten aan:</>}
            acties={!alleenLezen && <>
              <Button variant="akkoord" size="sm" disabled={bezig} onClick={() => void bewaar({ gekozen: advies.activiteiten, redenen: {} }, "Het advies is overgenomen.")}
                data-startactiviteiten-overnemen>Overnemen</Button>
              <Button size="sm" variant="secondary" onClick={startMetSet}>Aanpassen</Button>
            </>}>
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-ink">
              {advies.activiteiten.map((c) => (
                <li key={c}>{naam(c)}{advies.notities[c] && <span className="text-muted"> – {advies.notities[c]}</span>}</li>
              ))}
            </ul>
          </Voorstel>
        </Lijst>
      )}

      {!alleenLezen && !bewerk.open && s === "geen_advies" && !keuze && (
        <p className="mt-3 text-sm text-muted">
          Kies een aanleiding voor een advies, of <button type="button" className="focus-ring rounded text-lint hover:underline"
            onClick={startMetSet}>stel zelf een set samen</button>.
        </p>
      )}

      {alleenLezen && !keuze && s === "geen_advies" && <Leeg className="mt-3">Nog geen set gekozen.</Leeg>}

      {!bewerk.open && keuze && (
        <div className="mt-3" data-startactiviteiten-set>
          <p className="text-sm font-medium text-ink">Activiteiten in deze analyse</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-ink">
            {keuze.gekozen.map((c) => (
              <li key={c}>{naam(c)}{advies?.notities[c] && <span className="text-muted"> – {advies.notities[c]}</span>}</li>
            ))}
          </ul>
          {(wg.activiteiten_afwijkingen ?? []).length > 0 && (
            <>
              <p className="mt-3 text-sm font-medium text-ink">Afwijkingen van het advies</p>
              <ul className="mt-1 space-y-1 text-sm">
                {(wg.activiteiten_afwijkingen ?? []).map((c) => (
                  <li key={c} data-startactiviteiten-afwijking={c}>
                    <span className="text-ink">{naam(c)}</span>
                    <span className="text-muted"> ({keuze.gekozen.includes(c) ? "erbij" : "weggelaten"})</span>:{" "}
                    {keuze.redenen[c] || <span className="text-muted">geen reden</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {bewerk.open && (
        <div className="space-y-4" data-startactiviteiten-formulier>
          <Field label="Aanleiding" hint={DOSSIER_HINT.aanleiding}>
            <Select value={concept.aanleiding} data-startactiviteiten-aanleiding
              onChange={(e) => bewerk.zet({ ...concept, aanleiding: e.target.value })}>
              <option value="">Nog niet gekozen</option>
              {AANLEIDINGEN.map((a) => <option key={a.code} value={a.code}>{a.label}</option>)}
            </Select>
          </Field>
          <Field label="Toelichting op de aanleiding">
            <AutoTextarea value={concept.aanleidingTekst} rows={2} maxLength={4000} data-startactiviteiten-aanleiding-tekst
              onKeyDown={bewerk.toetsen(false)} onChange={(e) => bewerk.zet({ ...concept, aanleidingTekst: e.target.value })} />
          </Field>
          <Field label="Context" hint={DOSSIER_HINT.context}>
            <AutoTextarea value={concept.context} rows={2} maxLength={4000} data-startactiviteiten-context
              onKeyDown={bewerk.toetsen(false)} onChange={(e) => bewerk.zet({ ...concept, context: e.target.value })} />
          </Field>
          <fieldset data-startactiviteiten-doelen>
            <legend className="mb-1 flex w-full flex-wrap items-baseline gap-x-1.5 text-sm font-medium text-ink">
              Doel<span className="ml-auto text-xs font-normal text-faint">{DOSSIER_HINT.doel}</span>
            </legend>
            <ul className="space-y-1">
              {DOELEN.map((d) => (
                <li key={d.code}>
                  <label className="flex items-start gap-2 text-sm text-ink">
                    <input type="checkbox" className="mt-1" checked={concept.doelen.includes(d.code)} data-doel={d.code}
                      onChange={(e) => bewerk.zet({ ...concept, doelen: e.target.checked
                        ? [...concept.doelen, d.code] : concept.doelen.filter((c) => c !== d.code) })} />
                    {d.label}
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
          <Field label="Toelichting op het doel">
            <AutoTextarea value={concept.doelTekst} rows={2} maxLength={4000} data-startactiviteiten-doel-tekst
              onKeyDown={bewerk.toetsen(false)} onChange={(e) => bewerk.zet({ ...concept, doelTekst: e.target.value })} />
          </Field>
          <Field label="Projecttypologie">
            <Select value={concept.typologie} data-startactiviteiten-typologie
              onChange={(e) => bewerk.zet({ ...concept, typologie: e.target.value })}>
              <option value="">Nog niet gekozen</option>
              {TYPOLOGIEEN.map((t) => <option key={t.code} value={t.code}>{t.label}</option>)}
            </Select>
          </Field>
          {conceptAdvies?.open_punt && <Melding type="uitleg" compact>{conceptAdvies.open_punt}</Melding>}

          {!set && (
            <Leeg>
              Nog geen set gekozen.{" "}
              <button type="button" className="focus-ring rounded text-lint hover:underline" data-startactiviteiten-zelf
                onClick={() => zetSet({ gekozen: beginset(conceptCode, null), redenen: {} })}>Stel de set samen</button>
              {conceptAdvies && " (begint bij het advies)"}.
            </Leeg>
          )}

          {set && perHoofdactiviteit().map((h) => (
            <fieldset key={h.hoofd}>
              <legend className="text-sm font-medium text-ink">{h.hoofd}. {h.naam}</legend>
              <ul className="mt-1 space-y-1">
                {h.activiteiten.map((a) => {
                  const gekozen = set.gekozen.includes(a.code);
                  const wijkt = conceptAf.includes(a.code);
                  return (
                    <li key={a.code}>
                      <label className="flex items-center gap-2 text-sm text-ink">
                        <input type="checkbox" checked={gekozen} data-activiteit={a.code}
                          onChange={(e) => vink(a.code, e.target.checked)} />
                        {naam(a.code)}
                        {conceptAdvies?.activiteiten.includes(a.code) && <span className="text-xs text-muted">· in het advies</span>}
                      </label>
                      {wijkt && (
                        <div className="ml-6 mt-1">
                          <Field label={`Reden: ${gekozen ? "erbij" : "weggelaten"} (optioneel)`}>
                            <Input value={set.redenen[a.code] ?? ""} data-reden={a.code} maxLength={1000}
                              onKeyDown={bewerk.toetsen(true)}
                              onChange={(e) => zetSet({ ...set, redenen: { ...set.redenen, [a.code]: e.target.value } })} />
                          </Field>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </fieldset>
          ))}
          <BewerkVoet conflict={bewerk.conflict} onAnnuleer={bewerk.annuleer} onOpslaan={() => void bewerk.slaOp()} bezig={bewerk.bezig}
            gewijzigd={bewerk.gewijzigd} fout={bewerk.fout} />
        </div>
      )}
    </Kaart>
  );
}

