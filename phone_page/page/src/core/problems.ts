// What Voicewell says is wrong in a session, and the one tap that puts each right.
import { menuShown } from "./menu";
import type { PlaceOf } from "./place";
import type { Happening } from "./whole_page";

/** One thing wrong, and the button that puts it right. */
export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  // What a tap on it is, null while it can't be tapped.
  readonly button: { readonly label: string; readonly tapped: Happening | null };
}

/** @public What is wrong in the session on `place`, in the order Voicewell says it. */
export function problemsShown(place: PlaceOf<"in_session">): readonly ProblemShown[] {
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    // It opens the Menu, where there is one.
    button: { label: "Buy Credits", tapped: menuShown(place) === null ? null : { kind: "buy_credits_tapped" } },
  };
  const micOff: ProblemShown = {
    kind: "mic",
    line: "Your mic is off, so nobody can read what you say.",
    button: { label: "Turn on mic", tapped: { kind: "record_tapped" } },
  };
  return [...(place.creditsLow ? [low] : []), ...(place.recorder.kind === "off_but_wanted" ? [micOff] : [])];
}
