import type { AccountShown, Group, SignInMark, VoiceInGroup } from "../wire/front_desk_asks";
import { type Buying, nothingBought } from "./buying";
import type { Effect } from "./effect";
import { type GoogleButton, googleOffered } from "./google";
import { type Beginning, changes, type Into, machine, movesOrBegins, type StateOf, type StepTo } from "./machine";
import { nothingAsked, type RowAsk, rowTurnedTo } from "./row_ask";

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
      readonly googleButton: GoogleButton;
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

export function openedChecking(
  { mark, group }: Pick<SignInAt<"checking">, "mark" | "group">,
  effects: readonly Effect[],
): Beginning<SignInAt<"checking">> {
  return begins({ kind: "checking", mark, group, silent: false }, effects);
}

export function checkingNobody(from: SignInAt<"signed_in">, effects: readonly Effect[]): StepTo<SignInAt<"checking">> {
  return goes(from, { kind: "checking", mark: null, group: null, silent: false }, effects);
}

export function signedOutAs(
  from: SignInState,
  googleClientId: string,
  effects: readonly Effect[],
): StepTo<SignInAt<"signed_out">> {
  switch (from.kind) {
    case "checking":
    case "signing_in":
    case "signed_in":
      return goes(
        from,
        { kind: "signed_out", googleClientId, googleButton: googleOffered, group: from.group },
        effects,
      );
    case "signed_out":
      return changes(from, { googleClientId }, effects);
  }
}

export function signingInWith(
  from: SignInAt<"signed_out">,
  idToken: string,
  effects: readonly Effect[],
): StepTo<SignInAt<"signing_in">> {
  return goes(from, { kind: "signing_in", idToken, group: from.group, silent: false }, effects);
}

type AccountTold = Omit<AccountShown, "kind"> & Pick<Account, "group">;

export function signedInTo(
  from: SignInAt<"checking" | "signing_in">,
  told: AccountTold,
  effects: readonly Effect[],
): StepTo<SignInAt<"signed_in">> {
  const asks = {
    chosenVoice: null,
    buying: nothingBought,
    refund: nothingAsked("refund"),
    deletion: nothingAsked("deletion"),
    newGroup: nothingAsked("newGroup"),
  };
  return goes(from, { ...told, ...asks, kind: "signed_in" }, effects);
}

export function voiceChosen(from: SignInAt<"signed_in">, voice: VoiceInGroup): StepTo<SignInAt<"signed_in">> {
  const chosenVoice = movesOrBegins(from.chosenVoice, (was) => rowTurnedTo(was, voice), nothingAsked(voice));
  return changes(from, { chosenVoice }, []);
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
  readonly chosenVoice: RowAsk<VoiceInGroup> | null;
  readonly buying: Buying;
  readonly refund: RowAsk<"refund">;
  readonly deletion: RowAsk<"deletion">;
  readonly newGroup: RowAsk<"newGroup">;
}

export interface GoogleButtonShown {
  readonly kind: "google";
  readonly clientId: string;
  readonly stage: GoogleButton["kind"];
}

export function googleButtonOf(signIn: SignInAt<"signed_out">): GoogleButtonShown {
  return { kind: "google", clientId: signIn.googleClientId, stage: signIn.googleButton.kind };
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
