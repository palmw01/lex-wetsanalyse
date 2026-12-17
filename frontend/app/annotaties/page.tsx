import { AnnotatiesClient } from "@/components/annotaties/AnnotatiesClient";
import { weergaveUitParam, werkgebiedUitParam } from "@/lib/annotatieOverzicht";

export const metadata = { title: "Annotaties · Wetsanalyse" };

/** Het annotatie-overzicht. De pagina draagt zelf haar volle hoogte (er is geen globale chrome) en
 *  leest alleen de beginweergave en het werkgebied uit de URL; de rest doet de client. */
export default async function AnnotatiesPagina({
  searchParams,
}: {
  searchParams: Promise<{ weergave?: string; werkgebied?: string }>;
}) {
  const { weergave, werkgebied } = await searchParams;
  const wg = werkgebiedUitParam(werkgebied) ?? "";
  return <AnnotatiesClient beginWeergave={weergaveUitParam(weergave, !!wg)} beginWerkgebied={wg} />;
}
