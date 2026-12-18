/** Waarmee de naam van iets wat een run maakte, begint. */
export const VOORVOEGSELS = ["lex-bench-keten · ", "acc-test-", "Bench "];
export const inRunruimte = (naam) => typeof naam === "string" && VOORVOEGSELS.some((v) => naam.startsWith(v));
/** Of een aanroep iets verwijdert of wist: een DELETE, of een route die op verwijderen of wissen eindigt. */
export function isVerwijderend(methode, pad) {
    const zonderQuery = pad.split("?")[0];
    return methode.toUpperCase() === "DELETE" || /\/(verwijder|wis|wissen|verwijderen)$/.test(zonderQuery);
}
const NEE = (reden) => ({ mag: false, reden });
const JA = { mag: true, reden: "" };
const BULK = new Set(["groep", "verwijderen", "archiveren"]);
/** Hoort dit gesprek bij een testrun? De titel heeft het voorvoegsel, of het hangt in een werkgebied of onder een
 *  ouder die bij de run hoort. Gesprekken zijn per gebruiker gescopet, dus een gesprek van een ander is hier niet te
 *  lezen. */
async function gesprekInRunruimte(c, id, ik, diepte = 0) {
    const g = await c.bff("GET", `/api/gesprekken/${encodeURIComponent(id)}`);
    if (g.status !== 200)
        return NEE(`Het gesprek is niet te lezen (status ${g.status}); verwijderen kan alleen na controle.`);
    const gesprek = (g.data ?? {});
    if (inRunruimte(gesprek.titel))
        return JA;
    if (typeof gesprek.werkgebied_id === "string" && gesprek.werkgebied_id) {
        const w = await werkgebiedInRunruimte(c, gesprek.werkgebied_id, ik);
        if (w.mag)
            return JA;
    }
    if (typeof gesprek.ouder_id === "string" && gesprek.ouder_id && diepte < 5) {
        const o = await gesprekInRunruimte(c, gesprek.ouder_id, ik, diepte + 1);
        if (o.mag)
            return JA;
    }
    return NEE(`Dit gesprek ("${String(gesprek.titel)}") hoort niet bij een testrun: de titel begint niet met `
        + `${VOORVOEGSELS.join(" of ")}, en het hangt niet in een werkgebied of onder een gesprek van een run.`);
}
async function werkgebiedInRunruimte(c, id, ik) {
    const w = await c.bff("GET", `/api/werkgebieden/${encodeURIComponent(id)}`);
    if (w.status !== 200)
        return NEE(`Het werkgebied is niet te lezen (status ${w.status}); verwijderen kan alleen na controle.`);
    const wg = (w.data ?? {});
    if (!inRunruimte(wg.naam)) {
        return NEE(`Dit werkgebied ("${String(wg.naam)}") hoort niet bij een testrun: de naam begint niet met ${VOORVOEGSELS.join(" of ")}.`);
    }
    if (wg.aangemaakt_door !== ik)
        return NEE(`Dit werkgebied is gemaakt door een ander account dan ${ik}.`);
    return JA;
}
/** Mag deze verwijderende aanroep? Leest het object op (naam, wie het maakte) voor het oordeel. Een aanroep die niets
 *  verwijdert, mag altijd. */
export async function toetsVerwijderen(c, methode, pad, ik) {
    if (!isVerwijderend(methode, pad))
        return JA;
    const delen = pad.split("?")[0].split("/").filter(Boolean); // ["api", "gesprekken", "<id>", …]
    if (delen.length < 3 || BULK.has(delen[2]) || delen.includes("groep")) {
        return NEE("Een bulkroute verwijdert ook wat niet van deze run is. Gebruik `opruimen` voor de ruimte van een run.");
    }
    const [, soort, id] = delen;
    // Een passage losmaken van een begrip is een bewerking, geen verwijdering: de api zet de koppeling op `verwijderd` met
    // een revisie en een regel in de audit, en opnieuw koppelen herstelt haar. De werkplek heeft er *Losmaken* voor. Zonder
    // dit kon een agent een waarde die Lex bij het verkeerde begrip zette niet weghalen, en bleef "verschillende klassen"
    // staan (review Termijnen, 15 dec 2026). Alleen precies deze route; het begrip zelf verwijderen blijft dicht. En alleen
    // in een werkgebied van de run: werkgebieden zijn gedeeld, en een koppeling losmaken in het werkgebied van een ander
    // is ook een bewerking die een testrun daar niet doet (codereview I10, dec 2026).
    const losmaken = methode.toUpperCase() === "DELETE" && soort === "werkgebieden" && delen.length === 7
        && delen[3] === "begrippen" && delen[5] === "koppelingen";
    if (!ik)
        return NEE("Het account is niet te bepalen (/api/account/me); verwijderen kan alleen na controle.");
    if (losmaken)
        return werkgebiedInRunruimte(c, id, ik);
    if (soort === "gesprekken")
        return gesprekInRunruimte(c, id, ik);
    if (soort === "werkgebieden")
        return werkgebiedInRunruimte(c, id, ik);
    return NEE("Dit verwijdert iets wat gedeeld is (een annotatielaag, een generiek begrip, het beheer). Dat doet een testrun niet.");
}
/** Wat een run maakte: werkgebieden met het voorvoegsel die dit account maakte, en elk gesprek met het voorvoegsel,
 *  in zo'n werkgebied of onder zo'n gesprek (ook een deelgesprek van een deelgesprek). Deelgesprekken eerst. */
export function opruimplan(voorvoegsel, ik, werkgebieden, gesprekken) {
    if (!inRunruimte(voorvoegsel))
        throw new Error(`Het voorvoegsel moet beginnen met ${VOORVOEGSELS.join(" of ")}.`);
    const wg = werkgebieden.filter((w) => w.naam.startsWith(voorvoegsel) && w.aangemaakt_door === ik);
    const wgIds = new Set(wg.map((w) => w.id));
    const gekozen = new Set(gesprekken.filter((g) => g.titel.startsWith(voorvoegsel) || (g.werkgebied_id && wgIds.has(g.werkgebied_id)))
        .map((g) => g.id));
    let erbij = true;
    while (erbij) {
        erbij = false;
        for (const g of gesprekken) {
            if (g.ouder_id && gekozen.has(g.ouder_id) && !gekozen.has(g.id)) {
                gekozen.add(g.id);
                erbij = true;
            }
        }
    }
    const diepte = (g) => {
        let d = 0;
        for (let x = g; x.ouder_id; d++) {
            const ouder = gesprekken.find((o) => o.id === x.ouder_id);
            if (!ouder)
                break;
            x = ouder;
        }
        return d;
    };
    const lijst = gesprekken.filter((g) => gekozen.has(g.id)).sort((a, b) => diepte(b) - diepte(a));
    return { voorvoegsel, werkgebieden: wg, gesprekken: lijst };
}
/** Voer het plan uit: eerst de gesprekken (deelgesprekken vóór hun ouder), dan de werkgebieden; elk langs de vangrail. */
export async function voerUit(c, plan, ik) {
    const verwijderd = [];
    const geweigerd = [];
    const paden = [
        ...plan.gesprekken.map((g) => `/api/gesprekken/${encodeURIComponent(g.id)}`),
        ...plan.werkgebieden.map((w) => `/api/werkgebieden/${encodeURIComponent(w.id)}?verwachte_revisie=${w.revisie}`),
    ];
    for (const pad of paden) {
        const oordeel = await toetsVerwijderen(c, "DELETE", pad, ik);
        if (!oordeel.mag) {
            geweigerd.push(`${pad}: ${oordeel.reden}`);
            continue;
        }
        const r = await c.bff("DELETE", pad);
        if (r.status < 300)
            verwijderd.push(pad);
        else
            geweigerd.push(`${pad}: status ${r.status}`);
    }
    return { verwijderd, geweigerd };
}
/** Lees alles wat dit account ziet: alle werkgebieden, en de eigen gesprekken (actief én gearchiveerd), per pagina. */
export async function leesRuimte(c) {
    const me = await c.bff("GET", "/api/account/me");
    const ik = String(me.data?.userid ?? "");
    if (me.status !== 200 || !ik)
        throw new Error(`Het account is niet te bepalen (status ${me.status}).`);
    const w = await c.bff("GET", "/api/werkgebieden");
    if (w.status !== 200)
        throw new Error(`De werkgebieden zijn niet te lezen (status ${w.status}).`);
    const werkgebieden = (w.data?.werkgebieden ?? []);
    const gesprekken = [];
    for (let offset = 0; offset < 10_000; offset += 200) {
        const g = await c.bff("GET", `/api/gesprekken?limit=200&offset=${offset}`);
        if (g.status !== 200)
            throw new Error(`De gesprekken zijn niet te lezen (status ${g.status}).`);
        const pagina = g.data ?? [];
        gesprekken.push(...pagina);
        if (pagina.length < 200)
            break;
    }
    return { ik, werkgebieden, gesprekken };
}
