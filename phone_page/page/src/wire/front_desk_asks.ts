// Generated from voicewell.front_desk by `scripts/check write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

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
  readonly members: readonly Member[];
  readonly voices: readonly VoiceInGroup[];
  readonly credits: Money;
  readonly refundable: Money | null;
  readonly refunded: Money | null;
  readonly receipts: readonly Receipt[];
  readonly buy_offers: readonly BuyOffer[];
  readonly buy_terms: string;
}

export interface Group {
  readonly kind: "group";
  readonly id: GroupId;
  readonly name: MadeName;
}

export type GroupId = Named<number, "GroupId">;

export type MadeName = Named<string, "MadeName">;

export interface Member {
  readonly kind: "member";
  readonly group: GroupId;
  readonly account: AccountId;
  readonly name: MadeName;
  readonly you: boolean;
}

export type AccountId = Named<number, "AccountId">;

export interface VoiceInGroup {
  readonly kind: "voice_in_group";
  readonly group: GroupId;
  readonly id: VoiceId;
  readonly name: MadeName;
  readonly whose: Whose;
}

export type VoiceId = Named<string, "VoiceId">;

export type Whose = "yours" | "someones" | "nobodys";

export type Money = Named<string, "Money">;

export interface Receipt {
  readonly kind: "receipt";
  readonly group: MadeName;
  readonly started_at: TimeWritten;
  readonly ended_at: TimeWritten;
  readonly graphics_card: string;
  readonly hourly_price: Money;
  readonly start_up_minutes: number;
  readonly start_up_cost: Money;
  readonly session_minutes: number;
  readonly session_cost: Money;
  readonly translator: string;
  readonly input_tokens: number;
  readonly input_price: Money;
  readonly output_tokens: number;
  readonly output_price: Money;
  readonly translation_cost: Money;
  readonly total: Money;
  readonly credits_before: Money;
  readonly credits_after: Money;
  readonly out_of_credits: boolean;
}

export type TimeWritten = Named<string, "TimeWritten">;

export interface BuyOffer {
  readonly kind: "buy_offer";
  readonly pays: Money;
  readonly gets: Money;
}

export interface SignedOut {
  readonly kind: "signed_out";
  readonly google_client_id: string;
}

export interface SignIn {
  readonly kind: "sign_in";
  readonly google_id_token: string;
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

export interface BecomeAMember {
  readonly kind: "become_a_member";
  readonly sign_in: SignInMark;
  readonly guest_key: GuestKey;
}

export type GuestKey = Named<string, "GuestKey">;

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

export interface DeleteVoice {
  readonly kind: "delete_voice";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly voice: VoiceId;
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
}

export interface EndSessionFirst {
  readonly kind: "end_session_first";
}

export interface DeleteAccount {
  readonly kind: "delete_account";
  readonly sign_in: SignInMark;
}

export interface StartSession {
  readonly kind: "start_session";
  readonly sign_in: SignInMark;
  readonly group: GroupId;
  readonly host_key: HostKey;
}

export type HostKey = Named<string, "HostKey">;

export interface YourSession {
  readonly kind: "your_session";
  readonly hosting: boolean;
  readonly guest_key: GuestKey;
  readonly group_name: MadeName;
}

export interface AllRoomsBusy {
  readonly kind: "all_rooms_busy";
}

export interface NotAMember {
  readonly kind: "not_a_member";
}

export interface FollowStart {
  readonly kind: "follow_start";
  readonly key: PageKey;
}

export type PageKey = HostKey | GuestKey;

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

export interface SeeReceipt {
  readonly kind: "see_receipt";
  readonly host_key: HostKey;
}

export interface NoReceiptYet {
  readonly kind: "no_receipt_yet";
}

export const records = {
  see_account: {"sign_in": {"orNone": "text"}},
  account_shown: {"sign_in": "text", "groups": {"list": {"records": ["group"]}}, "members": {"list": {"records": ["member"]}}, "voices": {"list": {"records": ["voice_in_group"]}}, "credits": "text", "refundable": {"orNone": "text"}, "refunded": {"orNone": "text"}, "receipts": {"list": {"records": ["receipt"]}}, "buy_offers": {"list": {"records": ["buy_offer"]}}, "buy_terms": "text"},
  group: {"id": "whole_number", "name": "text"},
  member: {"group": "whole_number", "account": "whole_number", "name": "text", "you": "yes_or_no"},
  voice_in_group: {"group": "whole_number", "id": "text", "name": "text", "whose": {"words": ["yours", "someones", "nobodys"]}},
  receipt: {"group": "text", "started_at": "text", "ended_at": "text", "graphics_card": "text", "hourly_price": "text", "start_up_minutes": "whole_number", "start_up_cost": "text", "session_minutes": "whole_number", "session_cost": "text", "translator": "text", "input_tokens": "whole_number", "input_price": "text", "output_tokens": "whole_number", "output_price": "text", "translation_cost": "text", "total": "text", "credits_before": "text", "credits_after": "text", "out_of_credits": "yes_or_no"},
  buy_offer: {"pays": "text", "gets": "text"},
  signed_out: {"google_client_id": "text"},
  sign_in: {"google_id_token": "text"},
  sign_out: {"sign_in": "text"},
  make_group: {"sign_in": "text", "name": "text"},
  group_made: {"group": {"records": ["group"]}},
  become_a_member: {"sign_in": "text", "guest_key": "text"},
  became_a_member: {"group": {"records": ["group"]}},
  membership_refused: {"why": "text"},
  say_whose_voice: {"sign_in": "text", "group": "whole_number", "voice": "text", "mine": "yes_or_no"},
  delete_voice: {"sign_in": "text", "group": "whole_number", "voice": "text"},
  remove_member: {"sign_in": "text", "group": "whole_number", "account": "whole_number", "group_may_go": "yes_or_no"},
  buy: {"sign_in": "text", "offer": "whole_number"},
  checkout_opened: {"address": "text"},
  refund: {"sign_in": "text"},
  end_session_first: {},
  delete_account: {"sign_in": "text"},
  start_session: {"sign_in": "text", "group": "whole_number", "host_key": "text"},
  your_session: {"hosting": "yes_or_no", "guest_key": "text", "group_name": "text"},
  all_rooms_busy: {},
  not_a_member: {},
  follow_start: {"key": "text"},
  on_its_way: {"session": {"records": ["your_session"]}, "stage": {"words": ["renting", "setting_up"]}, "elapsed_seconds": "whole_number", "expected_seconds": "whole_number"},
  ready: {"session": {"records": ["your_session"]}, "address": "text"},
  start_failed: {"why": "text"},
  session_over: {"was_live": "yes_or_no"},
  end_or_cancel: {"host_key": "text"},
  billing_stopped: {},
  see_receipt: {"host_key": "text"},
  no_receipt_yet: {},
} as const satisfies Records;

export const asks = {
  "see_account": {
    "path": "/account",
    "asked": oneOf<SeeAccount>(records, ["see_account"]),
    "answers": oneOf<AccountShown | SignedOut>(records, ["account_shown", "signed_out"]),
  },
  "sign_in": {
    "path": "/sign-in",
    "asked": oneOf<SignIn>(records, ["sign_in"]),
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
  "delete_voice": {
    "path": "/voices/delete",
    "asked": oneOf<DeleteVoice>(records, ["delete_voice"]),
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
    "answers": oneOf<AccountShown | EndSessionFirst | SignedOut>(records, ["account_shown", "end_session_first", "signed_out"]),
  },
  "delete_account": {
    "path": "/account/delete",
    "asked": oneOf<DeleteAccount>(records, ["delete_account"]),
    "answers": oneOf<EndSessionFirst | SignedOut>(records, ["end_session_first", "signed_out"]),
  },
  "start_session": {
    "path": "/sessions",
    "asked": oneOf<StartSession>(records, ["start_session"]),
    "answers": oneOf<YourSession | AllRoomsBusy | NotAMember | SignedOut>(records, ["your_session", "all_rooms_busy", "not_a_member", "signed_out"]),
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
  "see_receipt": {
    "path": "/sessions/receipt",
    "asked": oneOf<SeeReceipt>(records, ["see_receipt"]),
    "answers": oneOf<Receipt | NoReceiptYet>(records, ["receipt", "no_receipt_yet"]),
  },
} as const;

export const KEY_BYTES = 32;

export const FIRST_START_SECONDS = 180;
