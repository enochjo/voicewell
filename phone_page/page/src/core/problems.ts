import type { Happening } from "./happening";
import { menuShown } from "./menu";
import type { PlaceOf, RecorderPart } from "./place";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  readonly button: { readonly label: string; readonly tapped: Happening | null };
}

type WhyOff = Extract<RecorderPart, { readonly kind: "off_but_wanted" }>["why"];

const micOff = "Your mic is off, so nobody can read what you say.";

const MIC_LINES: Readonly<Record<WhyOff, string>> = {
  not_allowed:
    "Your browser isn't allowed to use the mic, so nobody can read what you say. Allow it when you're asked, or in the browser's settings.",
  failed: micOff,
  stopped: micOff,
};

export function problemsShown(place: PlaceOf<"in_session">): readonly ProblemShown[] {
  const { creditsLow, recorder } = place;
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    button: { label: "Buy Credits", tapped: menuShown(place) === null ? null : { kind: "buy_credits_tapped" } },
  };
  const micProblem = (why: WhyOff): ProblemShown => ({
    kind: "mic",
    line: MIC_LINES[why],
    button: { label: "Turn on mic", tapped: { kind: "mic_tapped" } },
  });
  return [...(creditsLow ? [low] : []), ...(recorder.kind === "off_but_wanted" ? [micProblem(recorder.why)] : [])];
}
