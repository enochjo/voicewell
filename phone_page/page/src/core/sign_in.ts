import type { AccountShown, SignedOut, SignInMark, VoiceInGroup } from "../wire/front_desk_asks";
import { type Buying, nothingBought } from "./buying";
import type { EffectAtAnyTime, EffectOnEntering } from "./effect";
import { type GoogleButton, googleOffered } from "./google";
import { type GroupPicked, groupAmong, groupAtFirst, noGroup } from "./group_picked";
import type { Kept } from "./kept";
import { type Beginning, changes, machine, type StateOf, type StepTo } from "./machine";
import { awaitingAnswer, type Patience } from "./patience";
import { type Ask, nothingAsked } from "./row_ask";
import { noRowOpen, type RowOpen } from "./row_open";

export type VoiceAsks = "say_whose_voice" | "delete_voice";

export type ChosenVoice = RowOpen<VoiceInGroup, VoiceAsks>;

export interface Account {
  readonly told: AccountShown;
  readonly group: GroupPicked;
  readonly chosenVoice: ChosenVoice;
  readonly buying: Buying;
  readonly refund: Ask<"refund">;
  readonly deletion: Ask<"delete_account">;
  readonly newGroup: Ask<"make_group">;
}

type SigningIn =
  | {
      readonly kind: "checking";
      readonly mark: SignInMark;
      readonly group: GroupPicked;
      readonly patience: Patience;
    }
  | { readonly kind: "checking_nobody"; readonly group: GroupPicked; readonly patience: Patience }
  | {
      readonly kind: "signed_out";
      readonly told: SignedOut;
      readonly googleButton: GoogleButton;
      readonly group: GroupPicked;
    }
  | {
      readonly kind: "signing_in";
      readonly group: GroupPicked;
      readonly patience: Patience;
    }
  | ({ readonly kind: "signed_in" } & Account);

export interface SignInLeadsTo {
  readonly checking: "signed_out" | "signed_in";
  readonly checking_nobody: "signed_out" | "signed_in";
  readonly signed_out: "signing_in";
  readonly signing_in: "signed_out" | "signed_in";
  readonly signed_in: "signed_out" | "checking_nobody";
}

export type SignInState = StateOf<SigningIn, SignInLeadsTo>;

export type SignInAt<Kind extends SignInState["kind"]> = Extract<SignInState, { readonly kind: Kind }>;

const { begins, goes } = machine<SigningIn, SignInLeadsTo, "checking" | "checking_nobody">(null);

export function openedChecking(
  { signIn: mark, lastStart }: Pick<Kept, "signIn" | "lastStart">,
  effects: readonly EffectOnEntering[],
): Beginning<SignInAt<"checking" | "checking_nobody">> {
  const parts = { group: groupAtFirst(lastStart?.group ?? null), patience: awaitingAnswer };
  return mark === null
    ? begins({ ...parts, kind: "checking_nobody" }, effects)
    : begins({ ...parts, kind: "checking", mark }, effects);
}

export function checkingNobody(
  from: SignInAt<"signed_in">,
  effects: readonly EffectOnEntering[],
): StepTo<SignInAt<"checking_nobody">> {
  return goes(from, { kind: "checking_nobody", group: noGroup(from.group), patience: awaitingAnswer }, effects);
}

export function signedOutAs(
  from: SignInState,
  told: SignedOut,
  effects: readonly EffectAtAnyTime[],
): StepTo<SignInAt<"signed_out">> {
  switch (from.kind) {
    case "checking":
    case "checking_nobody":
    case "signing_in":
    case "signed_in":
      return goes(from, { kind: "signed_out", told, googleButton: googleOffered, group: from.group }, effects);
    case "signed_out":
      return changes(from, { told }, effects);
  }
}

export function signingInWith(
  from: SignInAt<"signed_out">,
  effects: readonly EffectOnEntering[],
): StepTo<SignInAt<"signing_in">> {
  return goes(from, { kind: "signing_in", group: from.group, patience: awaitingAnswer }, effects);
}

export function signedInTo(
  from: SignInAt<"checking" | "checking_nobody" | "signing_in">,
  told: AccountShown,
  effects: readonly EffectOnEntering[],
): StepTo<SignInAt<"signed_in">> {
  return goes(
    from,
    {
      kind: "signed_in",
      told,
      group: groupAmong(from.group, told),
      chosenVoice: noRowOpen<VoiceInGroup, VoiceAsks>(),
      buying: nothingBought,
      refund: nothingAsked<"refund">(),
      deletion: nothingAsked<"delete_account">(),
      newGroup: nothingAsked<"make_group">(),
    },
    effects,
  );
}

export function accountIn(signIn: SignInState): SignInAt<"signed_in"> | null {
  switch (signIn.kind) {
    case "signed_in":
      return signIn;
    case "checking":
    case "checking_nobody":
    case "signing_in":
    case "signed_out":
      return null;
  }
}

export interface GoogleButtonShown {
  readonly kind: "google";
  readonly clientId: string;
  readonly stage: GoogleButton["kind"];
}

export function googleButtonOf({ told, googleButton }: SignInAt<"signed_out">): GoogleButtonShown {
  return { kind: "google", clientId: told.google_client_id, stage: googleButton.kind };
}

export function googleButtonIn(signIn: SignInState): GoogleButtonShown | null {
  switch (signIn.kind) {
    case "signed_out":
      return googleButtonOf(signIn);
    case "checking":
    case "checking_nobody":
    case "signing_in":
    case "signed_in":
      return null;
  }
}
