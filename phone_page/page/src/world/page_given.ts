import { createContext, useContext } from "react";
import type { Happened } from "../core/happening";
import type { SignInState } from "../core/sign_in";
import type { World } from "./world";

interface PageGiven {
  readonly happened: Happened;
  readonly world: World;
  readonly signIn: SignInState;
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
