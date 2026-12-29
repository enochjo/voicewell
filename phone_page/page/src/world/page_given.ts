import { createContext, useContext } from "react";
import type { Reports } from "../core/happening";
import type { PageHeld } from "../core/held";
import type { WorldOfViews } from "./world";

interface PageGiven {
  readonly happened: Reports;
  readonly world: WorldOfViews;
  readonly page: PageHeld;
  readonly drawAgain: () => void;
}

const Given = createContext<PageGiven | null>(null);

export const PageGivenTo = Given.Provider;

export function usePage(): PageGiven {
  const given = useContext(Given);
  if (given === null) {
    throw new Error("Only a part of an open page is given it");
  }
  return given;
}
