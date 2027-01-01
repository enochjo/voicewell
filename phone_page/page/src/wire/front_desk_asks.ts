// Generated from voicewell.front_desk by `scripts/check write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { type GuestKey, type HostKey, type SessionKey } from "./keys";
import { type Named, oneOf, type Records } from "./read";

export interface SeeAccount {
  readonly kind: "see_account";
  readonly sign_in: SignInMark | null;
}

export type SignInMark = Named<string, "SignInMark">;

export interface AccountShown {
  readonly kind: "account_shown";
  readonly sign_in: SignInMark;
  readonly groups: readonly Group[];
  readonly members: readonly Member[] | null;
  readonly voices: readonly VoiceInGroup[];
  readonly money: Money | null;
}

export interface Group {
  readonly kind: "group";
  readonly id: GroupId;
  readonly name: string;
}

export type GroupId = Named<number, "GroupId">;

export interface Member {
  readonly kind: "member";
  readonly group: GroupId;
  readonly account: AccountId;
  readonly name: string;
  readonly you: boolean;
}

export type AccountId = Named<number, "AccountId">;

export interface VoiceInGroup {
  readonly kind: "voice_in_group";
  readonly group: GroupId;
  readonly id: VoiceId;
  readonly name: string;
  readonly whose: Whose;
}

export type VoiceId = Named<string, "VoiceId">;

export type Whose = "yours" | "someones" | "nobodys";

export interface Money {
  readonly kind: "money";
  readonly credits: string;
  readonly refundable: string | null;
  readonly refunded: string | null;
  readonly refund_days: number;
  readonly receipts: readonly Receipt[];
  readonly buy_offers: readonly BuyOffer[];
  readonly buy_terms: string;
}

export interface Receipt {
  readonly kind: "receipt";
  readonly group: string;
  readonly started_at: string;
  readonly ended_at: string;
  readonly graphics_card: string;
  readonly hourly_price: string;
  readonly start_up_minutes: number;
  readonly start_up_cost: string;
  readonly session_minutes: number;
  readonly session_cost: string;
  readonly translator: string;
  readonly input_tokens: number;
  readonly input_price: string;
  readonly output_tokens: number;
  readonly output_price: string;
  readonly translation_cost: string;
  readonly total: string;
  readonly credits_before: string;
  readonly credits_after: string;
  readonly out_of_credits: boolean;
  readonly speech_models: SpeechModels | null;
  readonly input_cost: string;
  readonly output_cost: string;
}

export interface SpeechModels {
  readonly kind: "speech_models";
  readonly ctc: ModelSize;
  readonly llm: ModelSize;
}

export type ModelSize = "300M" | "1B" | "3B" | "7B";

export interface BuyOffer {
  readonly kind: "buy_offer";
  readonly pays: string;
  readonly gets: string;
}

export interface SignedOut {
  readonly kind: "signed_out";
  readonly signs_in: ByGoogle | ByHostLink;
}

export interface ByGoogle {
  readonly kind: "by_google";
  readonly client_id: string;
}

export interface ByHostLink {
  readonly kind: "by_host_link";
}

export interface SignOut {
  readonly kind: "sign_out";
  readonly sign_in: SignInMark;
}

export interface MakeGroup {
  readonly kind: "make_group";
  readonly sign_in: SignInMark;
  readonly name: string;
}

export interface GroupMade {
  readonly kind: "group_made";
  readonly group: Group;
}

export interface DeleteVoice {
  readonly kind: "delete_voice";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly voice: VoiceId;
}

export interface SeeSpeechModels {
  readonly kind: "see_speech_models";
  readonly sign_in: SignInMark;
}

export interface SpeechModelsOffered {
  readonly kind: "speech_models_offered";
  readonly usual: SpeechModels;
  readonly pairs: readonly PairOffered[];
}

export interface PairOffered {
  readonly kind: "pair_offered";
  readonly speech_models: SpeechModels;
  readonly cards: readonly CardOffered[];
}

export interface CardOffered {
  readonly kind: "card_offered";
  readonly name: string;
  readonly memory_gb: number;
  readonly hourly_price: string;
}

export interface SpeechModelsNotOffered {
  readonly kind: "speech_models_not_offered";
}

export interface StartSession {
  readonly kind: "start_session";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly host_key: HostKey;
  readonly speech_models: SpeechModels | null;
}

export type YourSession = Hosting | Visiting;

export interface Hosting {
  readonly kind: "hosting";
  readonly host_key: HostKey;
  readonly guest_key: GuestKey;
  readonly group_name: string;
  readonly costs_credits: boolean;
}

export interface Visiting {
  readonly kind: "visiting";
  readonly guest_key: GuestKey;
  readonly group_name: string;
}

export interface AllRoomsBusy {
  readonly kind: "all_rooms_busy";
  readonly why: string;
}

export interface NotAMember {
  readonly kind: "not_a_member";
}

export interface FollowStart {
  readonly kind: "follow_start";
  readonly key: SessionKey;
}

export interface OnItsWay {
  readonly kind: "on_its_way";
  readonly session: YourSession;
  readonly stage: StartStage;
  readonly elapsed_seconds: number;
  readonly expected_seconds: number;
}

export type StartStage = "renting" | "setting_up";

export interface Ready {
  readonly kind: "ready";
  readonly session: YourSession;
  readonly address: string;
}

export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

export interface SessionOver {
  readonly kind: "session_over";
  readonly was_live: boolean;
}

export interface EndOrCancel {
  readonly kind: "end_or_cancel";
  readonly host_key: HostKey;
}

export interface BillingStopped {
  readonly kind: "billing_stopped";
}

export interface SignIn {
  readonly kind: "sign_in";
  readonly google_id_token: string;
}

export interface BecomeAMember {
  readonly kind: "become_a_member";
  readonly sign_in: SignInMark;
  readonly guest_key: GuestKey;
}

export interface BecameAMember {
  readonly kind: "became_a_member";
  readonly group: Group;
}

export interface MembershipRefused {
  readonly kind: "membership_refused";
  readonly why: string;
}

export interface SayWhoseVoice {
  readonly kind: "say_whose_voice";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly voice: VoiceId;
  readonly mine: boolean;
}

export interface RemoveMember {
  readonly kind: "remove_member";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly account: AccountId;
  readonly group_may_go: boolean;
}

export interface Buy {
  readonly kind: "buy";
  readonly sign_in: SignInMark;
  readonly offer: number;
}

export interface CheckoutOpened {
  readonly kind: "checkout_opened";
  readonly address: string;
}

export interface Refund {
  readonly kind: "refund";
  readonly sign_in: SignInMark;
  readonly amount: string;
}

export interface RefundableChanged {
  readonly kind: "refundable_changed";
  readonly account: AccountShown;
}

export interface EndSessionFirst {
  readonly kind: "end_session_first";
}

export interface DeleteAccount {
  readonly kind: "delete_account";
  readonly sign_in: SignInMark;
}

export interface SeeReceipt {
  readonly kind: "see_receipt";
  readonly host_key: HostKey;
}

export interface NoReceiptYet {
  readonly kind: "no_receipt_yet";
}

const records: Records = {
  see_account: {"sign_in": {"orNone": "text"}},
  account_shown: {"sign_in": "text", "groups": {"list": {"records": ["group"]}}, "members": {"orNone": {"list": {"records": ["member"]}}}, "voices": {"list": {"records": ["voice_in_group"]}}, "money": {"orNone": {"records": ["money"]}}},
  group: {"id": "whole number", "name": "text"},
  member: {"group": "whole number", "account": "whole number", "name": "text", "you": "yes or no"},
  voice_in_group: {"group": "whole number", "id": "text", "name": "text", "whose": {"words": ["yours", "someones", "nobodys"]}},
  money: {"credits": "text", "refundable": {"orNone": "text"}, "refunded": {"orNone": "text"}, "refund_days": "whole number", "receipts": {"list": {"records": ["receipt"]}}, "buy_offers": {"list": {"records": ["buy_offer"]}}, "buy_terms": "text"},
  receipt: {"group": "text", "started_at": "text", "ended_at": "text", "graphics_card": "text", "hourly_price": "text", "start_up_minutes": "whole number", "start_up_cost": "text", "session_minutes": "whole number", "session_cost": "text", "translator": "text", "input_tokens": "whole number", "input_price": "text", "output_tokens": "whole number", "output_price": "text", "translation_cost": "text", "total": "text", "credits_before": "text", "credits_after": "text", "out_of_credits": "yes or no", "speech_models": {"orNone": {"records": ["speech_models"]}}, "input_cost": "text", "output_cost": "text"},
  speech_models: {"ctc": {"words": ["300M", "1B", "3B", "7B"]}, "llm": {"words": ["300M", "1B", "3B", "7B"]}},
  buy_offer: {"pays": "text", "gets": "text"},
  signed_out: {"signs_in": {"records": ["by_google", "by_host_link"]}},
  by_google: {"client_id": "text"},
  by_host_link: {},
  sign_out: {"sign_in": "text"},
  make_group: {"sign_in": "text", "name": "text"},
  group_made: {"group": {"records": ["group"]}},
  delete_voice: {"sign_in": "text", "group": "whole number", "voice": "text"},
  see_speech_models: {"sign_in": "text"},
  speech_models_offered: {"usual": {"records": ["speech_models"]}, "pairs": {"list": {"records": ["pair_offered"]}}},
  pair_offered: {"speech_models": {"records": ["speech_models"]}, "cards": {"list": {"records": ["card_offered"]}}},
  card_offered: {"name": "text", "memory_gb": "whole number", "hourly_price": "text"},
  speech_models_not_offered: {},
  start_session: {"sign_in": "text", "group": "whole number", "host_key": "text", "speech_models": {"orNone": {"records": ["speech_models"]}}},
  hosting: {"host_key": "text", "guest_key": "text", "group_name": "text", "costs_credits": "yes or no"},
  visiting: {"guest_key": "text", "group_name": "text"},
  all_rooms_busy: {"why": "text"},
  not_a_member: {},
  follow_start: {"key": "text"},
  on_its_way: {"session": {"records": ["hosting", "visiting"]}, "stage": {"words": ["renting", "setting_up"]}, "elapsed_seconds": "whole number", "expected_seconds": "whole number"},
  ready: {"session": {"records": ["hosting", "visiting"]}, "address": "text"},
  start_failed: {"why": "text"},
  session_over: {"was_live": "yes or no"},
  end_or_cancel: {"host_key": "text"},
  billing_stopped: {},
  sign_in: {"google_id_token": "text"},
  become_a_member: {"sign_in": "text", "guest_key": "text"},
  became_a_member: {"group": {"records": ["group"]}},
  membership_refused: {"why": "text"},
  say_whose_voice: {"sign_in": "text", "group": "whole number", "voice": "text", "mine": "yes or no"},
  remove_member: {"sign_in": "text", "group": "whole number", "account": "whole number", "group_may_go": "yes or no"},
  buy: {"sign_in": "text", "offer": "whole number"},
  checkout_opened: {"address": "text"},
  refund: {"sign_in": "text", "amount": "text"},
  refundable_changed: {"account": {"records": ["account_shown"]}},
  end_session_first: {},
  delete_account: {"sign_in": "text"},
  see_receipt: {"host_key": "text"},
  no_receipt_yet: {},
};

export const asks = {
  "see_account": {
    "path": "/account",
    "asked": oneOf<SeeAccount>(records, ["see_account"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "sign_out": {
    "path": "/sign-out",
    "asked": oneOf<SignOut>(records, ["sign_out"]),
    "answers": oneOf<SignedOut>(records, ["signed_out"]),
  },
  "make_group": {
    "path": "/groups/new",
    "asked": oneOf<MakeGroup>(records, ["make_group"]),
    "answers": oneOf<GroupMade | SignedOut>(records, ["group_made", "signed_out"]),
  },
  "delete_voice": {
    "path": "/voices/delete",
    "asked": oneOf<DeleteVoice>(records, ["delete_voice"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "see_speech_models": {
    "path": "/speech-models",
    "asked": oneOf<SeeSpeechModels>(records, ["see_speech_models"]),
    "answers": oneOf<SpeechModelsOffered | SpeechModelsNotOffered | SignedOut>(records, ["speech_models_offered", "speech_models_not_offered", "signed_out"]),
  },
  "start_session": {
    "path": "/sessions",
    "asked": oneOf<StartSession>(records, ["start_session"]),
    "answers": oneOf<YourSession | AllRoomsBusy | NotAMember | SignedOut>(records, ["hosting", "visiting", "all_rooms_busy", "not_a_member", "signed_out"]),
  },
  "follow_start": {
    "path": "/sessions/progress",
    "asked": oneOf<FollowStart>(records, ["follow_start"]),
    "answers": oneOf<OnItsWay | Ready | StartFailed | SessionOver>(records, ["on_its_way", "ready", "start_failed", "session_over"]),
  },
  "end_or_cancel": {
    "path": "/sessions/end",
    "asked": oneOf<EndOrCancel>(records, ["end_or_cancel"]),
    "answers": oneOf<BillingStopped>(records, ["billing_stopped"]),
  },
  "sign_in": {
    "path": "/sign-in",
    "asked": oneOf<SignIn>(records, ["sign_in"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "become_a_member": {
    "path": "/groups/join",
    "asked": oneOf<BecomeAMember>(records, ["become_a_member"]),
    "answers": oneOf<BecameAMember | MembershipRefused | SignedOut>(records, ["became_a_member", "membership_refused", "signed_out"]),
  },
  "say_whose_voice": {
    "path": "/voices/whose",
    "asked": oneOf<SayWhoseVoice>(records, ["say_whose_voice"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "remove_member": {
    "path": "/groups/remove",
    "asked": oneOf<RemoveMember>(records, ["remove_member"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "buy": {
    "path": "/buy",
    "asked": oneOf<Buy>(records, ["buy"]),
    "answers": oneOf<CheckoutOpened | SignedOut>(records, ["checkout_opened", "signed_out"]),
  },
  "refund": {
    "path": "/refund",
    "asked": oneOf<Refund>(records, ["refund"]),
    "answers": oneOf<AccountShown | RefundableChanged | EndSessionFirst | SignedOut>(records, ["account_shown", "refundable_changed", "end_session_first", "signed_out"]),
  },
  "delete_account": {
    "path": "/account/delete",
    "asked": oneOf<DeleteAccount>(records, ["delete_account"]),
    "answers": oneOf<EndSessionFirst | SignedOut>(records, ["end_session_first", "signed_out"]),
  },
  "see_receipt": {
    "path": "/sessions/receipt",
    "asked": oneOf<SeeReceipt>(records, ["see_receipt"]),
    "answers": oneOf<Receipt | NoReceiptYet>(records, ["receipt", "no_receipt_yet"]),
  },
} as const;

export const KEY_BYTES = 32;

export const HOST_LINK_MARK = "host";

export const FIRST_START_SECONDS = 180;
