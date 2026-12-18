"use client";

import { OverzichtKaart } from "@/components/ui/Pagina";
import { teDoenStand } from "@/lib/status";

/** Een voorstel van Lex als kaartje in het raster van een overzicht (Begrippen, Regels; ADR-021 §7): een
 *  `OverzichtKaart` met de status *Te doen* en als gele regel wat Lex voorstelt (`teDoenStand`). Met `href` open je het
 *  voorstel op zijn pagina (een term op Begrippen); met `acties` beslis je op het kaartje zelf (*Regel maken* · *Niet
 *  nu*). Eén kaartje voor elk voorstel van Lex in een overzicht: geen eigen variant ernaast. */
export function VoorstelKaart({ titel, href, reden, sub, acties, children, ...data }: {
  titel: string;
  href?: string;
  /** De gele regel: wat het voorstel vraagt ("Voorstel van Lex: …"). */
  reden: string;
  sub?: React.ReactNode;
  acties?: React.ReactNode;
  children?: React.ReactNode;
} & Record<`data-${string}`, string | number | undefined>) {
  return (
    <OverzichtKaart {...data} data-voorstel-kaart="" titel={titel} href={href} stand={teDoenStand(reden)} sub={sub}
      acties={acties}>
      {children}
    </OverzichtKaart>
  );
}
