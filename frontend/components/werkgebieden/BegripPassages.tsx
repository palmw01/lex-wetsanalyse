"use client";

import { BronVerwijderdRegel } from "@/components/annotaties/BronVerwijderdRegel";
import { Uitklap } from "@/components/ui/Uitklap";
import { Leeg } from "@/components/ui/Leeg";

import { LinkButton, knopKlasse } from "@/components/ui/Button";
import { BeslisKnop } from "@/components/ui/BeslisKnop";
import { KlasseLabel, Lijst, LijstRij, PassageCitaat, StatusLabel } from "@/components/ui/Lijst";
import { MeerMenu, MenuKeuze, MenuKnop, MenuLink, MenuVerwijder } from "@/components/ui/MeerMenu";
import { RIJ_GEDIMD } from "@/components/ui/Pagina";
import { BegripBlok, type BegripWeergaveVorm } from "@/components/werkgebieden/BegripBlok";
import { Herbeoordeling } from "@/components/werkgebieden/Herbeoordeling";
import { beoordeelKoppelingen, bevestigKoppelingen, ontkoppel, wijzigKoppeling } from "@/lib/api";
import { ACTUALITEIT_LABEL, BEOORDELING_LABEL, KOPPELROL_LABEL, sorteerKoppelingen } from "@/lib/begrippen";
import { klasseLabel } from "@/lib/jas";
import { BevestigKnop } from "@/components/ui/BevestigKnop";
import type { Begrip, GeraakteKoppeling, KoppelBeoordeling, KoppelRol, Koppeling } from "@/lib/types";
import type { BegripMutatie } from "@/lib/useBegrip";
import { annotatieHref } from "@/lib/werkgebied";
import { artefactPad, elementPad } from "@/lib/werkgebiedPaden";

const ROLLEN = Object.keys(KOPPELROL_LABEL) as KoppelRol[];
const BEOORDELING_TOON = { akkoord: "groen", afgewezen: "rood", open: "neutraal" } as const;

const BULKKNOP = `focus-ring ${knopKlasse("secondary", "sm")}`;

/** De bronpassages van het begrip, elk een eigen rij: de letterlijke tekst zoals die gekoppeld werd, waar hij staat,
 *  en hoe het er nu mee staat. Een samenvatting vervangt de passages nooit. Akkoord is een vinkje in de rij; de rol,
 *  afwijzen, losmaken en de weg naar het element staan achter ⋯. */
export function BegripPassages({ id, begrip, muteer, geraakt, weergave }: {
  id: string;
  begrip: Begrip;
  muteer: BegripMutatie;
  /** Herbeoordelen (fase F1): de passages die veranderden, op koppeling-id. */
  geraakt?: Map<string, GeraakteKoppeling>;
  weergave: BegripWeergaveVorm;
}) {
  const passages = sorteerKoppelingen(begrip.koppelingen);
  const vervangen = begrip.status === "vervangen";
  // In één handeling: wat open staat en actueel is, en wat veranderde maar nog klopt. De rest vraagt een blik per passage.
  const open = passages.filter((k) => k.beoordeling === "open" && k.actualiteit === "actueel");
  const teBevestigen = [...(geraakt?.values() ?? [])].filter((g) => g.acties.includes("bevestigen"));
  return (
    <BegripBlok weergave={weergave} titel="Passages" telling={passages.length} data-blok="passages"
      acties={!vervangen && <>
        {open.length > 1 && (
          <BevestigKnop bevestigTekst={`${open.length} akkoord?`} className={BULKKNOP}
            titel="Zet alle open, actuele passages op akkoord."
            onBevestig={async () => { await muteer((r) => beoordeelKoppelingen(id, begrip.id, {
              verwachte_revisie: r, koppeling_ids: open.map((k) => k.id), beoordeling: "akkoord" })); }}>
            Alle open akkoord ({open.length})
          </BevestigKnop>
        )}
        {teBevestigen.length > 1 && (
          <BevestigKnop bevestigTekst={`${teBevestigen.length} bevestigen?`} className={BULKKNOP}
            titel="Deze passages veranderden, maar het begrip klopt nog. De oude bewijsstand blijft."
            onBevestig={async () => { await muteer((r) => bevestigKoppelingen(id, begrip.id, {
              verwachte_revisie: r, koppeling_ids: teBevestigen.map((g) => g.koppeling_id) })); }}>
            Klopt nog, alle {teBevestigen.length}
          </BevestigKnop>
        )}
        {/* Naar de pagina Markeringen met dit begrip als doel (vraag gebruiker 17 dec 2026): één plek om markeringen te
            kiezen, geen eigen venster met een bronboom ernaast. */}
        <LinkButton size="sm" variant="secondary" href={artefactPad(id, "begrippen", { deel: "markeringen", voor: begrip.id })}>
          Passages toevoegen
        </LinkButton>
      </>}>
      {passages.length === 0 ? (
        <Leeg>Nog geen passages. Een begrip krijgt zijn onderbouwing uit de annotaties: voeg de passages toe die
          het aanduiden of de definitie dragen.</Leeg>
      ) : (
        <Lijst label="Passages van dit begrip">
          {passages.map((k) => (
            <Passage key={k.id} id={id} begrip={begrip} koppeling={k} muteer={muteer} geraakt={geraakt?.get(k.id)} />
          ))}
        </Lijst>
      )}
    </BegripBlok>
  );
}

function Passage({ id, begrip, koppeling: k, muteer, geraakt }: {
  id: string;
  begrip: Begrip;
  koppeling: Koppeling;
  muteer: BegripMutatie;
  geraakt?: GeraakteKoppeling;
}) {
  const wijzig = (w: { beoordeling?: KoppelBeoordeling; rol?: KoppelRol }) =>
    muteer((r) => wijzigKoppeling(id, begrip.id, k.id, { verwachte_revisie: r, ...w }));
  // Elke passage heeft dezelfde knoppen; voor een schermlezer zegt de naam bij welke passage ze horen.
  const bij = `“${k.bewijs.tekst}”`;
  const vervangen = begrip.status === "vervangen";
  const open = k.beoordeling === "open";
  return (
    <LijstRij data-passage={k.element_id} className={k.beoordeling === "afgewezen" ? `${RIJ_GEDIMD} px-2` : ""}
      titel={<PassageCitaat tekst={k.bewijs.tekst} />}
      meta={
        <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
          <KlasseLabel klasse={k.bewijs.klasse} klein />
          <span>{k.bewijs.vindplaats} · {KOPPELROL_LABEL[k.rol]}</span>
        </span>
      }
      status={<>
        {!open && (
          <StatusLabel toon={BEOORDELING_TOON[k.beoordeling]} uitleg={k.beoordeeld_door ? `Door ${k.beoordeeld_door}` : undefined}>
            {BEOORDELING_LABEL[k.beoordeling]}
          </StatusLabel>
        )}
        {open && !vervangen && (
          <BeslisKnop soort="akkoord" label={`Akkoord met ${bij}`} onBevestig={async () => { await wijzig({ beoordeling: "akkoord" }); }} />
        )}
        <MeerMenu label={`Acties: ${bij}`}>
          {(sluit) => <>
            {!vervangen && ROLLEN.map((r) => (
              <MenuKeuze key={r} gekozen={k.rol === r} onClick={() => { sluit(); void wijzig({ rol: r }); }}>{KOPPELROL_LABEL[r]}</MenuKeuze>
            ))}
            {!vervangen && (open ? (
              <MenuKnop ariaLabel={`Wijs ${bij} af`} onClick={() => { sluit(); void wijzig({ beoordeling: "afgewezen" }); }}>Afwijzen</MenuKnop>
            ) : (
              <MenuKnop ariaLabel={`Beoordeling van ${bij} terugzetten`} onClick={() => { sluit(); void wijzig({ beoordeling: "open" }); }}>Beoordeling terugzetten</MenuKnop>
            ))}
            <MenuLink href={elementPad(k.element_id, id)} ariaLabel={`Open het element ${bij}`}>Element</MenuLink>
            <MenuLink href={annotatieHref(k.bewijs.eigenaar_iri, k.element_id)} ariaLabel={`Bekijk ${bij} in de annotatie`}>Bekijk in de annotatie</MenuLink>
            {!vervangen && (
              <MenuVerwijder vraag="Losmaken?" ariaLabel={`Maak ${bij} los van dit begrip`}
                titel="Maakt de passage los van dit begrip; de annotatie blijft staan."
                onBevestig={async () => { await muteer((r) => ontkoppel(id, begrip.id, k.id, r)); }}>Losmaken</MenuVerwijder>
            )}
          </>}
        </MeerMenu>
      </>}>
      {k.vervangt && (
        <Uitklap className="mt-1" samenvatting={<>Vervangt een eerdere passage</>}>
          <p className="mt-0.5">
            Toen: “{k.vervangt.bewijs.tekst}” · {klasseLabel(k.vervangt.bewijs.klasse)} · {k.vervangt.bewijs.vindplaats}
          </p>
        </Uitklap>
      )}
      {(k.bevestigingen?.length ?? 0) > 0 && (
        <p className="mt-1 text-xs text-muted">
          Na een wijziging bevestigd door {k.bevestigingen!.at(-1)!.door}; de stand van het koppelen blijft bewaard.
        </p>
      )}
      {geraakt && <Herbeoordeling id={id} begrip={begrip} geraakt={geraakt} muteer={muteer} />}
      {!geraakt && k.bron_verwijderd && <BronVerwijderdRegel b={k.bron_verwijderd} />}
      {!geraakt && !k.bron_verwijderd && (k.actualiteit !== "actueel" || !k.annotatie_beoordeeld) && (
        <p className="mt-1 text-xs text-aandacht-geel-tekst">
          {[k.actualiteit !== "actueel" && ACTUALITEIT_LABEL[k.actualiteit],
            k.actualiteit === "actueel" && !k.annotatie_beoordeeld && "annotatie nog niet door een jurist beoordeeld"]
            .filter(Boolean).join(" · ")}
        </p>
      )}
    </LijstRij>
  );
}

