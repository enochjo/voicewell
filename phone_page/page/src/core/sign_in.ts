import type { AccountShown, Group, VoiceInGroup } from "../wire/front_desk_asks";
import { type Into, machine, type StateOf } from "./machine";

type SigningIn =
  | {
      readonly kind: "checking";
      readonly mark: string | null;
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

export function openedChecking(mark: string | null, group: Group | null): SignInAt<"checking"> {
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

export function signedInTo(from: LeadsSignInTo<"signed_in">, account: Account): SignInAt<"signed_in"> {
  return goes(from, { ...account, kind: "signed_in" });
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
  readonly ask: Exclude<RowAsk, "hosting">;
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

export type RowAsk = "asking" | "hosting" | "unreached" | null;
