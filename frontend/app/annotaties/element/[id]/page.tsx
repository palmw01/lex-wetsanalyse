import { ElementPagina } from "@/components/annotaties/ElementPagina";
import { werkgebiedUitParam } from "@/lib/annotatieOverzicht";

export const metadata = { title: "JAS-element · Wetsanalyse" };

export default async function Pagina({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ werkgebied?: string }>;
}) {
  const [{ id }, { werkgebied }] = await Promise.all([params, searchParams]);
  return <ElementPagina key={id} id={id} werkgebiedId={werkgebiedUitParam(werkgebied)} />;
}
