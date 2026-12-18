import { describe, expect, it, vi } from "vitest";

// De kennisbank en het origineel van een kennisvoorstel (codereview dec 2026, FL2/FL3).
const aanroepen: { pad: string; init: Record<string, unknown> }[] = [];
vi.mock("@/app/api/_lib/session", () => ({ sessionUserId: async () => "u1", geenSessie: () => new Response(null, { status: 401 }) }));
vi.mock("@/app/api/_lib/proxy", () => ({
  proxy: async (pad: string, init: Record<string, unknown>) => {
    aanroepen.push({ pad, init });
    return new Response("x", { headers: { "Content-Type": "application/pdf" } });
  },
}));

const { GET: kennisbank } = await import("./route");
const { GET: bestand } = await import("../admin/kennisvoorstellen/[id]/bestand/route");

describe("/api/kennisbank", () => {
  it("geeft de query-params door (de peildatum)", async () => {
    await kennisbank(new Request("http://x/api/kennisbank?peildatum=2026-01-01"));
    expect(aanroepen.at(-1)?.pad).toBe("/v1/kennisbank?peildatum=2026-01-01");
  });

  it("zonder params het kale adres", async () => {
    await kennisbank(new Request("http://x/api/kennisbank"));
    expect(aanroepen.at(-1)?.pad).toBe("/v1/kennisbank");
  });
});

describe("/api/admin/kennisvoorstellen/[id]/bestand", () => {
  it("zet nosniff en private no-store zelf, met een ruime wachttijd", async () => {
    const res = await bestand(new Request("http://x"), { params: Promise.resolve({ id: "k 1" }) });
    expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
    expect(res.headers.get("Cache-Control")).toBe("private, no-store");
    expect(aanroepen.at(-1)?.pad).toBe("/v1/admin/kennisvoorstellen/k%201/bestand");
    expect(aanroepen.at(-1)?.init).toMatchObject({ admin: true, timeoutMs: 60_000 });
  });
});
