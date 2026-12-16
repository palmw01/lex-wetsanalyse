import { describe, expect, it } from "vitest";

import { BEGRIP_KEUZES, filtersUitParams, kaartUrl, kort, paramsVan } from "./begrippenOverzicht";
import { ALLE, TE_DOEN } from "./teDoen";

describe("begrippenoverzicht", () => {
  it("leest de filters uit de URL en laat onzin vallen; meer statussen lezen als de eerste geldige", () => {
    const f = filtersUitParams(new URLSearchParams("q=termijn&status=onzin&status=concept&status=geaccordeerd&werkgebied=w%2F1"));
    expect(f).toEqual({ q: "termijn", status: "concept", werkgebied: "", generiek: false, mijn: false });
    expect(filtersUitParams(new URLSearchParams("mijn=1")).mijn).toBe(true);
    expect(filtersUitParams(new URLSearchParams("")).status).toBe(ALLE);
  });

  it("schrijft dezelfde filters terug, met de api-namen voor werkgebied en mijn", () => {
    const f = { q: " termijn ", status: "geaccordeerd" as const, werkgebied: "wg-1", generiek: false, mijn: true };
    expect(paramsVan(f, "pagina").toString()).toBe("q=termijn&status=geaccordeerd&werkgebied=wg-1&mijn=1");
    expect(paramsVan(f, "api").toString()).toBe("q=termijn&status=geaccordeerd&te_doen=false&werkgebied_id=wg-1&mijn=true");
    expect(paramsVan({ q: "", status: ALLE, werkgebied: "", generiek: false, mijn: false }, "api").toString()).toBe("");
    // Heen en terug: de URL geeft dezelfde filters.
    expect(filtersUitParams(paramsVan(f, "pagina"))).toEqual({ ...f, q: "termijn" });
  });

  it("heeft de chips Alle · Te doen · de statussen; Te doen gaat als te_doen naar de api", () => {
    expect(BEGRIP_KEUZES.map((k) => k.waarde)).toEqual([ALLE, TE_DOEN, "geaccordeerd", "concept", "vervangen"]);
    const f = filtersUitParams(new URLSearchParams(`status=${TE_DOEN}`));
    expect(f.status).toBe(TE_DOEN);
    expect(paramsVan(f, "pagina").get("status")).toBe(TE_DOEN);
    expect(paramsVan(f, "api").toString()).toBe("te_doen=true");
  });

  it("klikt door naar de kaart in zijn werkgebied", () => {
    expect(kaartUrl("wg 1", "b-2")).toBe("/werkgebieden/wg%201/begrippen/b-2");
  });

  it("kort een definitie in op een woordgrens met een weglatingsteken", () => {
    expect(kort("a  b", 10)).toBe("a b");
    expect(kort("x".repeat(30), 10)).toBe(`${"x".repeat(10)}…`);
  });
});
