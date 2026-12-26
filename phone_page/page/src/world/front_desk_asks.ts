// Generated from voicewell.front_desk by `scripts/check write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { oneOf, type Records } from "./read";

/** @public */
export interface SeeAccount {
  readonly kind: "see_account";
  readonly sign_in: string | null;
}

/** @public */
export interface AccountShown {
  readonly kind: "account_shown";
  readonly sign_in: string;
  readonly groups: readonly Group[];
  readonly members: readonly Member[];
  readonly voices: readonly VoiceInGroup[];
  readonly credits: string;
  readonly refundable: string | null;
  readonly refunded: string | null;
  readonly receipts: readonly Receipt[];
  readonly buy_offers: readonly BuyOffer[];
  readonly buy_terms: string;
}

/** @public */
export interface Group {
  readonly kind: "group";
  readonly id: number;
  readonly name: string;
}

/** @public */
export interface Member {
  readonly kind: "member";
  readonly group: number;
  readonly account: number;
  readonly name: string;
  readonly you: boolean;
}

/** @public */
export interface VoiceInGroup {
  readonly kind: "voice_in_group";
  readonly group: number;
  readonly id: string;
  readonly name: string;
  readonly whose: Whose;
}

/** @public */
export type Whose = "yours" | "someones" | "nobodys";

/** @public */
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
}

/** @public */
export interface BuyOffer {
  readonly kind: "buy_offer";
  readonly pays: string;
  readonly gets: string;
}

/** @public */
export interface SignedOut {
  readonly kind: "signed_out";
  readonly google_client_id: string;
}

/** @public */
export interface SignIn {
  readonly kind: "sign_in";
  readonly google_id_token: string;
}

/** @public */
export interface SignOut {
  readonly kind: "sign_out";
  readonly sign_in: string;
}

/** @public */
export interface MakeGroup {
  readonly kind: "make_group";
  readonly sign_in: string;
  readonly name: string;
}

/** @public */
export interface GroupMade {
  readonly kind: "group_made";
  readonly group: Group;
}

/** @public */
export interface BecomeAMember {
  readonly kind: "become_a_member";
  readonly sign_in: string;
  readonly guest_key: string;
}

/** @public */
export interface BecameAMember {
  readonly kind: "became_a_member";
  readonly group: Group;
}

/** @public */
export interface MembershipRefused {
  readonly kind: "membership_refused";
  readonly why: string;
}

/** @public */
export interface SayWhoseVoice {
  readonly kind: "say_whose_voice";
  readonly sign_in: string;
  readonly group: number;
  readonly voice: string;
  readonly mine: boolean;
}

/** @public */
export interface DeleteVoice {
  readonly kind: "delete_voice";
  readonly sign_in: string;
  readonly group: number;
  readonly voice: string;
}

/** @public */
export interface RemoveMember {
  readonly kind: "remove_member";
  readonly sign_in: string;
  readonly group: number;
  readonly account: number;
  readonly group_may_go: boolean;
}

/** @public */
export interface Buy {
  readonly kind: "buy";
  readonly sign_in: string;
  readonly offer: number;
}

/** @public */
export interface CheckoutOpened {
  readonly kind: "checkout_opened";
  readonly address: string;
}

/** @public */
export interface Refund {
  readonly kind: "refund";
  readonly sign_in: string;
}

/** @public */
export interface EndSessionFirst {
  readonly kind: "end_session_first";
}

/** @public */
export interface DeleteAccount {
  readonly kind: "delete_account";
  readonly sign_in: string;
}

/** @public */
export interface StartSession {
  readonly kind: "start_session";
  readonly sign_in: string;
  readonly group: number;
  readonly host_key: string;
}

/** @public */
export interface YourSession {
  readonly kind: "your_session";
  readonly hosting: boolean;
  readonly guest_key: string;
  readonly group_name: string;
}

/** @public */
export interface AllRoomsBusy {
  readonly kind: "all_rooms_busy";
}

/** @public */
export interface NotAMember {
  readonly kind: "not_a_member";
}

/** @public */
export interface FollowStart {
  readonly kind: "follow_start";
  readonly key: string;
}

/** @public */
export interface OnItsWay {
  readonly kind: "on_its_way";
  readonly session: YourSession;
  readonly stage: StartStage;
  readonly elapsed_seconds: number;
  readonly expected_seconds: number;
}

/** @public */
export type StartStage = "renting" | "setting_up";

/** @public */
export interface Ready {
  readonly kind: "ready";
  readonly session: YourSession;
  readonly address: string;
}

/** @public */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** @public */
export interface SessionOver {
  readonly kind: "session_over";
  readonly was_live: boolean;
}

/** @public */
export interface EndOrCancel {
  readonly kind: "end_or_cancel";
  readonly host_key: string;
}

/** @public */
export interface BillingStopped {
  readonly kind: "billing_stopped";
}

/** @public */
export interface SeeReceipt {
  readonly kind: "see_receipt";
  readonly host_key: string;
}

/** @public */
export interface NoReceiptYet {
  readonly kind: "no_receipt_yet";
}

// What the fields of each record read hold.
const records: Records = {
  see_account: {"sign_in": {"orNone": "text"}},
  account_shown: {"sign_in": "text", "groups": {"list": {"records": ["group"]}}, "members": {"list": {"records": ["member"]}}, "voices": {"list": {"records": ["voice_in_group"]}}, "credits": "text", "refundable": {"orNone": "text"}, "refunded": {"orNone": "text"}, "receipts": {"list": {"records": ["receipt"]}}, "buy_offers": {"list": {"records": ["buy_offer"]}}, "buy_terms": "text"},
  group: {"id": "whole number", "name": "text"},
  member: {"group": "whole number", "account": "whole number", "name": "text", "you": "yes or no"},
  voice_in_group: {"group": "whole number", "id": "text", "name": "text", "whose": {"words": ["yours", "someones", "nobodys"]}},
  receipt: {"group": "text", "started_at": "text", "ended_at": "text", "graphics_card": "text", "hourly_price": "text", "start_up_minutes": "whole number", "start_up_cost": "text", "session_minutes": "whole number", "session_cost": "text", "translator": "text", "input_tokens": "whole number", "input_price": "text", "output_tokens": "whole number", "output_price": "text", "translation_cost": "text", "total": "text", "credits_before": "text", "credits_after": "text", "out_of_credits": "yes or no"},
  buy_offer: {"pays": "text", "gets": "text"},
  signed_out: {"google_client_id": "text"},
  sign_in: {"google_id_token": "text"},
  sign_out: {"sign_in": "text"},
  make_group: {"sign_in": "text", "name": "text"},
  group_made: {"group": {"records": ["group"]}},
  become_a_member: {"sign_in": "text", "guest_key": "text"},
  became_a_member: {"group": {"records": ["group"]}},
  membership_refused: {"why": "text"},
  say_whose_voice: {"sign_in": "text", "group": "whole number", "voice": "text", "mine": "yes or no"},
  delete_voice: {"sign_in": "text", "group": "whole number", "voice": "text"},
  remove_member: {"sign_in": "text", "group": "whole number", "account": "whole number", "group_may_go": "yes or no"},
  buy: {"sign_in": "text", "offer": "whole number"},
  checkout_opened: {"address": "text"},
  refund: {"sign_in": "text"},
  end_session_first: {},
  delete_account: {"sign_in": "text"},
  start_session: {"sign_in": "text", "group": "whole number", "host_key": "text"},
  your_session: {"hosting": "yes or no", "guest_key": "text", "group_name": "text"},
  all_rooms_busy: {},
  not_a_member: {},
  follow_start: {"key": "text"},
  on_its_way: {"session": {"records": ["your_session"]}, "stage": {"words": ["renting", "setting_up"]}, "elapsed_seconds": "whole number", "expected_seconds": "whole number"},
  ready: {"session": {"records": ["your_session"]}, "address": "text"},
  start_failed: {"why": "text"},
  session_over: {"was_live": "yes or no"},
  end_or_cancel: {"host_key": "text"},
  billing_stopped: {},
  see_receipt: {"host_key": "text"},
  no_receipt_yet: {},
};

/** @public */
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

/** @public */
export const keyBytes = 32;

/** @public */
export const firstStartSeconds = 180;
