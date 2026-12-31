import { mayBuy } from "./account";
import type { Happening } from "./happening";
import { menuOf } from "./menu";
import type { PlaceOf } from "./place";
import type { SignInState } from "./sign_in";

export interface ProblemShown {
  readonly kind: "credits" | "mic";
  readonly line: string | null;
  readonly button: { readonly label: string; readonly tapped: Happening | null } | null;
}

const MIC_OFF: ProblemShown = {
  kind: "mic",
  line: null,
  button: { label: "Turn on mic", tapped: { kind: "mic_tapped" } },
};

export function problemsShown(place: PlaceOf<"in_session">, signIn: SignInState): readonly ProblemShown[] {
  const { creditsLow, recorder } = place;
  const low: ProblemShown = {
    kind: "credits",
    line: "Credits are running low.",
    button: cantBuy(signIn)
      ? null
      : { label: "Buy Credits", tapped: menuOf(place) === null ? null : { kind: "buy_credits_tapped" } },
  };
  return [...(creditsLow ? [low] : []), ...(recorder.kind === "off" ? [MIC_OFF] : [])];
}

const cantBuy = (signIn: SignInState) => signIn.kind === "signed_in" && signIn.money !== null && !mayBuy(signIn.money);
