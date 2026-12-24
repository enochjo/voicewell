// What every part of the Phone page is drawn under, so no part hands it down to another.
import { createContext, useContext } from "react";
import type { SignIn } from "../core/sign_in";
import type { Happened } from "../core/whole_page";
import type { World } from "./world";

/** What any part of an open page may use. */
interface PageGiven {
  /** Says, once, what its person did. */
  readonly happened: Happened;
  readonly world: World;
  readonly signIn: SignIn;
}

const Given = createContext<PageGiven | null>(null);

/** Gives `value` to every part drawn inside it. */
export const PageGivenTo = Given.Provider;

/** What the part calling it is given. */
export function usePage(): PageGiven {
  const given = useContext(Given);
  if (given === null) {
    throw new Error("Only a part of an open page is given it");
  }
  return given;
}
