import type { AccountShown, Group, SignInMark, VoiceInGroup } from "../wire/front_desk_asks";

export type SignInState =
  | {
      readonly kind: "checking";
      readonly mark: SignInMark | null;
      readonly group: Group | null;
      readonly silent: boolean;
    }
  | {
      readonly kind: "signed_out";
      readonly googleClientId: string;
      readonly googleButton: GoogleButtonStage;
      readonly group: Group | null;
    }
  | {
      readonly kind: "signing_in";
      readonly idToken: string;
      readonly group: Group | null;
      readonly silent: boolean;
    }
  | ({ readonly kind: "signed_in" } & Account);

export interface Account extends Omit<AccountShown, "kind"> {
  readonly group: Group | null;
  readonly chosenVoice: ChosenVoice | null;
  readonly buyNote: string | null;
  readonly refund: RowAsk;
  readonly deletion: RowAsk;
  readonly makingGroup: boolean;
  readonly groupNote: string | null;
}

export interface ChosenVoice {
  readonly voice: VoiceInGroup;
  readonly ask: Exclude<RowAsk, "hosting">;
}

type GoogleButtonStage = "offered" | "failed";

export interface GoogleButtonShown {
  readonly kind: "google";
  readonly clientId: string;
  readonly stage: GoogleButtonStage;
}

export function googleButtonOf(signIn: Extract<SignInState, { readonly kind: "signed_out" }>): GoogleButtonShown {
  return { kind: "google", clientId: signIn.googleClientId, stage: signIn.googleButton };
}

export type RowAsk = "asking" | "hosting" | "unreached" | null;
