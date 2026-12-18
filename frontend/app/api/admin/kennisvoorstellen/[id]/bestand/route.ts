// Het origineel van het document van een kennisvoorstel, na de vrijgave (plan contenttoets-bronnen, T2). Altijd als
// bijlage met `nosniff`, en privé; een beheerder mét 2FA. De BFF zet die headers zelf, zoals bij een eigen document.
import { proxy } from "@/app/api/_lib/proxy";
import { geenSessie, sessionUserId } from "@/app/api/_lib/session";
import { pathSegment } from "@/lib/url";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const door = await sessionUserId();
  if (!door) return geenSessie();
  const { id } = await params;
  const res = await proxy(`/v1/admin/kennisvoorstellen/${pathSegment(id)}/bestand`, {
    admin: true, headers: { "X-User-Id": door }, timeoutMs: 60_000,
  });
  res.headers.set("X-Content-Type-Options", "nosniff");
  res.headers.set("Cache-Control", "private, no-store");
  return res;
}
