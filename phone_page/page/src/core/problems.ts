import { mayBuy } from "./account";
import type { Happening } from "./happening";
import { menuOf } from "./menu";
import type { PlaceOf, RecorderPart } from "./place";
import type { SignInState } from "./sign_in";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string;
  readonly button: { readonly label: string; readonly tapped: Happening | null } | null;
}

type WhyOff = Extract<RecorderPart, { readonly kind: "off_but_wanted" }>["why"];

const MIC_OFF = "Your mic is off.";

const MIC_LINES: Readonly<Record<WhyOff, string>> = {
  not_allowed: "Your browser isn't allowed to use the mic. Allow it when you're asked, or in the browser's settings.",
  failed: MIC_OFF,
  stopped: MIC_OFF,
};

export function problemsShown(place: PlaceOf<"in_session">, signIn: SignInState): readonly ProblemShown[] {
  const { creditsLow, recorder } = place;
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low. The session ends when they run out.",
    button: cantBuy(signIn)
      ? null
      : { label: "Buy Credits", tapped: menuOf(place) === null ? null : { kind: "buy_credits_tapped" } },
  };
  const micProblem = (why: WhyOff): ProblemShown => ({
    kind: "mic",
    line: MIC_LINES[why],
    button: { label: "Turn on mic", tapped: { kind: "mic_tapped" } },
  });
  return [...(creditsLow ? [low] : []), ...(recorder.kind === "off_but_wanted" ? [micProblem(recorder.why)] : [])];
}

const cantBuy = (signIn: SignInState) => signIn.kind === "signed_in" && signIn.money !== null && !mayBuy(signIn.money);
