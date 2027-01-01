import type {
  AccountShown,
  Group,
  Member,
  SignInMark,
  SpeechModels,
  SpeechModelsOffered,
  VoiceInGroup,
} from "../wire/front_desk_asks";
import type { AnsweredTo, AskFailed } from "./front_desk";

export type SignInState =
  | {
      readonly kind: "checking";
      readonly mark: SignInMark | null;
      readonly untriedHostLink: HostLink | null;
      readonly group: Group | null;
      readonly speechModels: SpeechModels | null;
      readonly silent: boolean;
    }
  | {
      readonly kind: "signed_out";
      readonly signsIn: SignInWay;
      readonly group: Group | null;
      readonly speechModels: SpeechModels | null;
    }
  | {
      readonly kind: "signing_in";
      readonly idToken: string;
      readonly group: Group | null;
      readonly speechModels: SpeechModels | null;
      readonly silent: boolean;
    }
  | ({ readonly kind: "signed_in" } & Account);

export interface HostLink {
  readonly mark: SignInMark;
}

export interface Account extends Omit<AccountShown, "kind"> {
  readonly toldAt: number;
  readonly askedAnewAt: number | null;
  readonly group: Group | null;
  readonly speechModels: SpeechModels | null;
  readonly offered: SpeechModelsOffered | null;
  readonly asks: AccountAsks;
}

export interface AccountAsks {
  readonly refund: RefundAsked | null;
  readonly removals: readonly Removal[];
  readonly deletion: DeletionAsked | null;
  readonly ownTaps: readonly OwnTap[];
  readonly keepsTap: boolean;
  readonly newGroup: "asking" | "unreached" | null;
}

type DeletionAsked =
  | { readonly stage: "keeping_taps" | "asking"; readonly refundable: string | null }
  | { readonly stage: "offered"; readonly failed: RefundFailed | "not_yours" };

export type RefundFailed = AskFailed | "changed";

export type RefundAsked =
  | { readonly stage: "offered"; readonly failed: RefundFailed }
  | { readonly stage: "waiting"; readonly amount: string; readonly failed: RefundFailed | null }
  | { readonly stage: "asking"; readonly amount: string };

export type Removal = { readonly of: NameRemovable } & (
  | { readonly stage: "waiting"; readonly failed: "unreached" | null }
  | { readonly stage: "asking" }
);

export type Removable = NameRemovable | Refundable;

export type NameRemovable =
  | { readonly kind: "remove_member" | "leave_group" | "delete_group"; readonly member: Member }
  | { readonly kind: "delete_voice"; readonly voice: VoiceInGroup };

export interface Refundable {
  readonly kind: "refund";
  readonly amount: string;
}

interface OwnTap {
  readonly voice: VoiceInGroup;
  readonly mine: boolean;
}

export type SignedIn = Extract<SignInState, { readonly kind: "signed_in" }>;

export type ModelKind = "ctc" | "llm";

export type SignInWay = GoogleButtonShown | { readonly kind: "host_link" };

export interface GoogleButtonShown {
  readonly kind: "google";
  readonly clientId: string;
  readonly stage: "offered" | "failed";
}

export function asksChanged(account: SignedIn, change: Partial<AccountAsks>): SignedIn {
  return { ...account, asks: { ...account.asks, ...change } };
}

export const isAskAnew = (
  { askedAnewAt }: Account,
  { asked, askedAt }: Pick<AnsweredTo, "asked" | "askedAt">,
): boolean => asked.kind === "see_account" && askedAnewAt !== null && askedAt >= askedAnewAt;
