"use client";

import { Sectie } from "@/components/ui/Lijst";
import { Kaart } from "@/components/ui/Pagina";

/** Waar een object (een begrip, een afleidingsregel) staat: op zijn eigen pagina, of naast het gesprek in een paneel. */
export type ObjectWeergaveVorm = "pagina" | "paneel";

/** Een blok van een object (begrip of afleidingsregel, ADR-021 §4): op de pagina een kaart, naast het gesprek een sectie
 *  zonder rand (daar staat al een paneel omheen). Elk blok van een begrip en een regel is dit blok; `data-blok` noemt het,
 *  zodat de vormtest de volgorde kan vergelijken. */
export function ObjectBlok({ weergave, titel, telling, toelichting, acties, children, ...rest }: {
  weergave: ObjectWeergaveVorm;
  titel: string;
  telling?: number;
  toelichting?: React.ReactNode;
  acties?: React.ReactNode;
  children: React.ReactNode;
} & Omit<React.HTMLAttributes<HTMLElement>, "title">) {
  return weergave === "pagina"
    ? <Kaart titel={titel} telling={telling} toelichting={toelichting} acties={acties} {...rest}>{children}</Kaart>
    : <Sectie titel={titel} telling={telling} toelichting={toelichting} acties={acties} niveau={3} {...rest}>{children}</Sectie>;
}
