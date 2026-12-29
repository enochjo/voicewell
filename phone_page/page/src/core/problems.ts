import type { Reported } from "./happening";
import { menuOf } from "./menu";
import { TURN_ON_MIC_SHOWN } from "./mic";
import type { PlaceOf } from "./place";
import type { RecorderPart } from "./recorder";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  readonly button: { readonly label: string; readonly tapped: Reported | null };
}

const micProblem = (line: string): ProblemShown => ({
  kind: "mic",
  line,
  button: { label: TURN_ON_MIC_SHOWN, tapped: { kind: "mic_tapped" } },
});

export function problemsShown(place: PlaceOf<"in_session">): readonly ProblemShown[] {
  const { credits, recorder } = place;
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    button: {
      label: "Buy Credits",
      tapped: menuOf(place) === null ? null : { kind: "menu_button_tapped", opens: "credits" },
    },
  };
  return [...(credits?.low === true ? [low] : []), ...micProblems(recorder)];
}

function micProblems(recorder: RecorderPart): readonly ProblemShown[] {
  switch (recorder.kind) {
    case "not_allowed":
      return [
        micProblem(
          "Your browser isn't allowed to use the mic, so nobody can read what you say. Allow it when you're asked, or in the browser's settings.",
        ),
      ];
    case "off_but_wanted":
      return [micProblem("Your mic is off, so nobody can read what you say.")];
    case "waiting":
    case "reading":
    case "ready":
    case "record_starting":
    case "recording":
      return [];
  }
}
