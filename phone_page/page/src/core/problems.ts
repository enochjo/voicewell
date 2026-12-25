import type { Happening } from "./happening";
import { menuShown } from "./menu";
import type { PlaceOf } from "./place";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  readonly button: { readonly label: string; readonly tapped: Happening | null };
}

export function problemsShown(place: PlaceOf<"in_session">): readonly ProblemShown[] {
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    button: { label: "Buy Credits", tapped: menuShown(place) === null ? null : { kind: "buy_credits_tapped" } },
  };
  const micOff: ProblemShown = {
    kind: "mic",
    line: "Your mic is off, so nobody can read what you say.",
    button: { label: "Turn on mic", tapped: { kind: "mic_tapped" } },
  };
  return [...(place.creditsLow ? [low] : []), ...(place.recorder.kind === "off_but_wanted" ? [micOff] : [])];
}
