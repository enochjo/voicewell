import type { Reported } from "./happening";
import { menuOf } from "./menu";
import { TURN_ON_MIC_SHOWN } from "./mic";
import type { PlaceOf } from "./place";
import type { RecorderPart, WhyOff } from "./recorder";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  readonly button: { readonly label: string; readonly tapped: Reported | null };
}

const MIC_OFF = "Your mic is off, so nobody can read what you say.";

const MIC_LINES: Readonly<Record<WhyOff, string>> = {
  not_allowed:
    "Your browser isn't allowed to use the mic, so nobody can read what you say. Allow it when you're asked, or in the browser's settings.",
  failed: MIC_OFF,
  stopped: MIC_OFF,
};

export function problemsShown(place: PlaceOf<"in_session">): readonly ProblemShown[] {
  const { creditsLow, recorder } = place;
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    button: {
      label: "Buy Credits",
      tapped: menuOf(place) === null ? null : { kind: "menu_button_tapped", opens: "credits" },
    },
  };
  return [...(creditsLow ? [low] : []), ...micProblems(recorder)];
}

function micProblems(recorder: RecorderPart): readonly ProblemShown[] {
  switch (recorder.kind) {
    case "off_but_wanted":
      return [
        {
          kind: "mic",
          line: MIC_LINES[recorder.why],
          button: { label: TURN_ON_MIC_SHOWN, tapped: { kind: "mic_tapped" } },
        },
      ];
    case "waiting":
    case "reading":
    case "ready":
    case "record_starting":
    case "recording":
      return [];
  }
}
