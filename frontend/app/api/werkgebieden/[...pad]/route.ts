import { proxy } from "@/app/api/_lib/proxy";
import { geenSessie, sessionUserId } from "@/app/api/_lib/session";
import { isPuntSegment, pathSegment } from "@/lib/url";
import { isWerkgebiedRoute } from "@/lib/werkgebied";

export const dynamic = "force-dynamic";
type Params = { params: Promise<{ pad: string[] }> };

/** De routes die de bronbomen uit de graaf halen en daarom 90 s krijgen in plaats van de standaard 30 s. */
const LANGE_ROUTES = ["export", "elementen", "annotatie-werkvoorraad", "herbeoordelingen", "dekking", "toets"];

async function forward(req: Request, { params }: Params) {
  const user = await sessionUserId();
  if (!user) return geenSessie();
  const { pad } = await params;
  // Geen generieke upstream-proxy: alleen de vormen uit `isWerkgebiedRoute`. Een `..` weigert de
  // middleware al; dit is het tweede net.
  if (pad.some(isPuntSegment) || !isWerkgebiedRoute(pad))
    return Response.json({ detail: "Onbekende werkgebiedroute." }, { status: 404 });
  // De query gaat ongewijzigd mee: `verwachte_revisie` bij DELETE, `limit` bij de audit.
  return proxy(`/v1/werkgebieden/${pad.map(pathSegment).join("/")}${new URL(req.url).search}`, {
    method: req.method,
    headers: { "X-User-Id": user, "Content-Type": "application/json" },
    ...(req.method !== "GET" && req.method !== "DELETE" ? { body: await req.text() } : {}),
    // De inventaris haalt per regeling de bronboom uit de graaf; bij een paar grote wetten duurt
    // dat langer dan de standaard 30 s. Koppelen (ook een nieuw begrip uit een selectie) toetst de
    // elementen tegen diezelfde inventaris.
    // De annotatie-werkvoorraad (fase B) haalt dezelfde bronbomen op, net als herbeoordelen en de
    // dekking (fase F1). De export leest dat allemaal en zet er nog een PDF van. De werkgebiedtoets (fase 3c) doet
    // het werk van herbeoordelingen, dekking en werkvoorraad samen.
    ...(LANGE_ROUTES.includes(pad[1])
      || (pad[1] === "begrippen" && req.method === "POST")
      // *Begrip maken* op een regelvoorstel toetst de passage tegen dezelfde inventaris.
      || (pad[1] === "regels" && pad[4] === "uitvoerbegrip")
      ? { timeoutMs: 90_000 } : {}),
  });
}
export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
