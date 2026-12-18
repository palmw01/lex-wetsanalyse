import { afterEach, describe, expect, it, vi } from "vitest";

// De wachttijd per route: wat de bronbomen uit de graaf haalt krijgt 90 s, de rest de standaard van `proxy()` (30 s).
const verzoeken: { pad: string; init?: { method?: string; timeoutMs?: number } }[] = [];

vi.mock("@/app/api/_lib/session", () => ({ sessionUserId: async () => "u1", geenSessie: () => new Response(null, { status: 401 }) }));
vi.mock("@/app/api/_lib/proxy", () => ({
  proxy: async (pad: string, init?: { method?: string; timeoutMs?: number }) => {
    verzoeken.push({ pad, init });
    return Response.json({});
  },
}));

const { GET, POST } = await import("./route");
const params = (...pad: string[]) => ({ params: Promise.resolve({ pad }) });

afterEach(() => { verzoeken.length = 0; });

describe("/api/werkgebieden/[...pad] – wachttijd", () => {
  it.each(["toets", "dekking", "herbeoordelingen", "elementen", "annotatie-werkvoorraad"])("%s krijgt 90 s", async (route) => {
    await GET(new Request(`http://x/api/werkgebieden/w1/${route}`), params("w1", route));
    expect(verzoeken[0].pad).toBe(`/v1/werkgebieden/w1/${route}`);
    expect(verzoeken[0].init?.timeoutMs).toBe(90_000);
  });

  it("een gewone route houdt de standaard", async () => {
    await GET(new Request("http://x/api/werkgebieden/w1/audit"), params("w1", "audit"));
    expect(verzoeken[0].init?.timeoutMs).toBeUndefined();
  });

  it("een nieuw begrip (POST onder begrippen) krijgt 90 s", async () => {
    await POST(new Request("http://x/api/werkgebieden/w1/begrippen", { method: "POST", body: "{}" }), params("w1", "begrippen"));
    expect(verzoeken[0].init?.timeoutMs).toBe(90_000);
  });

  it("*Begrip maken* op een regelvoorstel krijgt 90 s, met de query ongewijzigd", async () => {
    const pad = ["w1", "regels", "voorstellen", "v1", "uitvoerbegrip"];
    await POST(new Request(`http://x/api/werkgebieden/${pad.join("/")}?vorm=kort`, { method: "POST", body: "{}" }),
      params(...pad));
    expect(verzoeken[0].pad).toBe("/v1/werkgebieden/w1/regels/voorstellen/v1/uitvoerbegrip?vorm=kort");
    expect(verzoeken[0].init?.timeoutMs).toBe(90_000);
  });
});
