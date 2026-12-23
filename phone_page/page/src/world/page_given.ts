// What every part of the Phone page is drawn under, so no part hands it down to another.
import { createContext, useContext } from "react";
import type { SignIn } from "../pure_piece/sign_in";
import { type Clock, realClock } from "./clock";
import type { Happened, World } from "./world";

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

/** The clock this part is drawn under: its World's; or the browser's own for one shown with no page around it, as the
 * Benchmark's Viewer shows the conversation. */
export function useClock(): Clock {
  return useContext(Given)?.world.clock ?? realClock;
}
