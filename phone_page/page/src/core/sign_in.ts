import type {
  AccountShown,
  Group,
  Member,
  SignInMark,
  SpeechModels,
  SpeechModelsOffered,
  VoiceInGroup,
} from "../wire/front_desk_asks";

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
  readonly group: Group | null;
  readonly speechModels: SpeechModels | null;
  readonly offered: SpeechModelsOffered | null;
  readonly buyNote: string | null;
  readonly removals: readonly Removal[];
  readonly refund: Exclude<RowAsk, "asking"> | "changed";
  readonly deletion: RowAsk | "keeping_taps" | "not_yours";
  readonly ownTaps: readonly OwnTap[];
  readonly keepsTap: boolean;
  readonly newGroup: Exclude<RowAsk, "hosting">;
}

export type Removable =
  | { readonly kind: "remove_member" | "leave_group" | "delete_group"; readonly member: Member }
  | { readonly kind: "delete_voice"; readonly voice: VoiceInGroup }
  | { readonly kind: "refund"; readonly amount: string };

export interface Removal {
  readonly of: Removable;
  readonly stage: "waiting" | "asking" | "unreached";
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

export type RowAsk = "asking" | "hosting" | "unreached" | null;
