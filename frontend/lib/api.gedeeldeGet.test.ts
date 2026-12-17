import { afterEach, describe, expect, it, vi } from "vitest";

import { lijstBegrippen, maakBegrip } from "@/lib/api";

afterEach(() => vi.unstubAllGlobals());

function antwoord(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("lijstBegrippen deelt een lopend verzoek (gedeeldeGet)", () => {
  it("laat gelijktijdige identieke aanroepen één verzoek delen, met een eigen kopie per aanroeper", async () => {
    const f = vi.fn(async () => antwoord({ begrippen: [{ id: "b1" }] }));
    vi.stubGlobal("fetch", f);
    const [a, b] = await Promise.all([lijstBegrippen("wg1"), lijstBegrippen("wg1")]);
    expect(f).toHaveBeenCalledTimes(1);
    expect(a).toEqual(b);
    expect(a).not.toBe(b);
  });

  it("vraagt na afloop weer vers, ook na een fout", async () => {
    const f = vi.fn(async () => antwoord({ detail: "kapot" }, 500));
    vi.stubGlobal("fetch", f);
    await expect(lijstBegrippen("wg1")).rejects.toBeTruthy();
    f.mockImplementation(async () => antwoord({ ok: true }));
    expect(await lijstBegrippen("wg1")).toEqual({ ok: true });
    expect(f).toHaveBeenCalledTimes(2);
  });

  it("deelt niet tussen verschillende adressen", async () => {
    const f = vi.fn(async () => antwoord({}));
    vi.stubGlobal("fetch", f);
    await Promise.all([lijstBegrippen("wg1"), lijstBegrippen("wg2")]);
    expect(f).toHaveBeenCalledTimes(2);
  });
});

describe("een mutatie vergeet de lopende gedeelde GET's (FL1)", () => {
  it("een herlaadactie na een mutatie sluit niet aan bij een GET van vóór de mutatie", async () => {
    let stand = "oud";
    let losGet: (() => void) | undefined;
    const f = vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") { stand = "nieuw"; return antwoord({ ok: true }); }
      const nu = stand;
      if (!losGet) await new Promise<void>((r) => { losGet = r; });
      return antwoord({ stand: nu });
    });
    vi.stubGlobal("fetch", f);
    const vooraf = lijstBegrippen("wg1");
    await vi.waitFor(() => expect(losGet).toBeDefined());
    await maakBegrip("wg1", { term: "x" } as never).catch(() => undefined);
    const erna = lijstBegrippen("wg1");
    losGet?.();
    expect(await vooraf).toEqual({ stand: "oud" });
    expect(await erna).toEqual({ stand: "nieuw" });
    expect(f).toHaveBeenCalledTimes(3);
  });
});
