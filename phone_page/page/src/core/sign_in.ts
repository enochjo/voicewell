import type { AccountShown, Group, SignInMark, VoiceInGroup } from "../wire/front_desk_asks";
import { type Beginning, begun, type Into, machine, type StateOf } from "./machine";
import { nothingAsked, type RowAsk } from "./row_ask";

type SigningIn =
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

export interface SignInLeadsTo {
  readonly checking: "checking" | "signed_out" | "signed_in";
  readonly signed_out: "signed_out" | "signing_in";
  readonly signing_in: "signing_in" | "signed_out" | "signed_in";
  readonly signed_in: "signed_in" | "signed_out" | "checking";
}

export type SignInState = StateOf<SigningIn>;

export type SignInAt<Kind extends SignInState["kind"]> = Extract<SignInState, { readonly kind: Kind }>;

export type LeadsSignInTo<Kind extends SignInState["kind"]> = SignInAt<Into<SignInLeadsTo, Kind>>;

const { begins, goes } = machine<SigningIn, SignInLeadsTo, "checking">();

export function openedChecking(mark: SignInMark | null, group: Group | null): Beginning<SignInAt<"checking">> {
  return begins({ kind: "checking", mark, group, silent: false });
}

export function checkingNobody(from: SignInAt<"signed_in">): SignInAt<"checking"> {
  return goes(from, { kind: "checking", mark: null, group: null, silent: false });
}

export function signedOutAs(from: LeadsSignInTo<"signed_out">, googleClientId: string): SignInAt<"signed_out"> {
  return goes(from, { kind: "signed_out", googleClientId, googleButton: "offered", group: from.group });
}

export function signingInWith(from: SignInAt<"signed_out">, idToken: string): SignInAt<"signing_in"> {
  return goes(from, { kind: "signing_in", idToken, group: from.group, silent: false });
}

type AccountTold = Omit<Account, "refund" | "deletion" | "makingGroup">;

export function signedInTo(from: LeadsSignInTo<"signed_in">, told: AccountTold): SignInAt<"signed_in"> {
  switch (from.kind) {
    case "signed_in": {
      const { refund, deletion, makingGroup } = from;
      return goes(from, { ...told, kind: "signed_in", refund, deletion, makingGroup });
    }
    case "checking":
    case "signing_in": {
      return goes(from, {
        ...told,
        kind: "signed_in",
        refund: begun(nothingAsked),
        deletion: begun(nothingAsked),
        makingGroup: false,
      });
    }
  }
}

export function voiceChosen(from: SignInAt<"signed_in">, voice: VoiceInGroup): SignInAt<"signed_in"> {
  return goes(from, { ...from, chosenVoice: { voice, ask: begun(nothingAsked) } });
}

export function accountIn(signIn: SignInState): SignInAt<"signed_in"> | null {
  switch (signIn.kind) {
    case "signed_in":
      return signIn;
    case "checking":
    case "signing_in":
    case "signed_out":
      return null;
  }
}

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
  readonly ask: RowAsk;
}

type GoogleButtonStage = "offered" | "failed";

export interface GoogleButtonShown {
  readonly kind: "google";
  readonly clientId: string;
  readonly stage: GoogleButtonStage;
}

export function googleButtonOf(signIn: SignInAt<"signed_out">): GoogleButtonShown {
  return { kind: "google", clientId: signIn.googleClientId, stage: signIn.googleButton };
}

export function googleButtonIn(signIn: SignInState): GoogleButtonShown | null {
  switch (signIn.kind) {
    case "signed_out":
      return googleButtonOf(signIn);
    case "checking":
    case "signing_in":
    case "signed_in":
      return null;
  }
}
