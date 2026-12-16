import { AnnotatiePaginaSchil } from "@/components/annotaties/AnnotatiePaginaSchil";
import { NodeAnnotatiePaneel } from "@/components/annotaties/NodeAnnotatiePaneel";
import { Melding } from "@/components/ui/Melding";
import { overzichtUrl } from "@/lib/annotatieOverzicht";

export const metadata = { title: "Annotatie · Wetsanalyse" };

/** Een bronnode-annotatie als eigen pagina – in de gedeelde paginaschil. */
export default async function NodeAnnotatiePagina({ searchParams }: {
  searchParams: Promise<{ bron_iri?: string; snapshot_id?: string; element?: string; werkgebied?: string }>;
}) {
  const { bron_iri, snapshot_id, element, werkgebied } = await searchParams;
  // Vanuit het overzicht van een werkgebied: de pagina weet in welke analyse je kijkt (het begrip op de reviewkaart), en
  // *Alle annotaties* gaat terug naar dat overzicht.
  const werkgebiedId = werkgebied && /^[A-Za-z0-9-]{1,64}$/.test(werkgebied) ? werkgebied : undefined;
  return (
    <AnnotatiePaginaSchil titel="Annotatie" terugHref={overzichtUrl("alle", werkgebiedId)}>
      {bron_iri ? (
        // Een `key` per bronnode: een link naar een andere bepaling (bv. "overspant meerdere
        // bepalingen") is een soft navigation naar dezelfde pagina. Zonder key bleef het paneel
        // staan met de selectie, tab en graafstand van de vorige bepaling.
        <NodeAnnotatiePaneel key={`${bron_iri}:${snapshot_id ?? ""}`} doel={{ bron_iri, snapshot_id }} beginElement={element} werkgebiedId={werkgebiedId} />
      ) : (
        <div className="p-5">
          <Melding type="uitleg">De bronnode ontbreekt in deze link.</Melding>
        </div>
      )}
    </AnnotatiePaginaSchil>
  );
}
