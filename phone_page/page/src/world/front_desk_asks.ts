// Generated from voicewell.front_desk.website.asks by `uv run python scripts/checks/phone_page_types.py write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import { oneOf, type Records } from "./read";

/** @public
 * Who the Phone is signed in as, with the mark it keeps, None for none.
 */
export interface SeeAccount {
  readonly kind: "see_account";
  readonly sign_in: string | null;
}

/** @public
 * The Account signed in to with the mark `sign_in`, which the Phone keeps. `refundable` is what a refund would pay back
 * now, and `refunded` what was since Credits were last bought. `receipts` are newest first. `buy_offers` is empty while
 * the Account may not buy, and `buy_terms` says what is taken from a payment. `groups` are in the order made.
 */
export interface AccountShown {
  readonly kind: "account_shown";
  readonly sign_in: string;
  readonly groups: readonly Group[];
  readonly credits: string;
  readonly refundable: string | null;
  readonly refunded: string | null;
  readonly receipts: readonly Receipt[];
  readonly buy_offers: readonly BuyOffer[];
  readonly buy_terms: string;
}

/** @public
 * One Group, as its Members see it.
 */
export interface Group {
  readonly kind: "group";
  readonly id: number;
  readonly name: string;
}

/** @public
 * What one ended session cost its Host, as it is stored, sent to the Phone page and shown to the owner. Money is in words,
 * such as $0.13, and the two token prices are per million. The start-up's cost and the session's add up to what the
 * graphics card cost.
 */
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

/** @public
 * What a buyer `pays`, such as $10, and the Credits that `gets` at Stripe's standard fee, such as $8.47.
 */
export interface BuyOffer {
  readonly kind: "buy_offer";
  readonly pays: string;
  readonly gets: string;
}

/** @public
 * The Phone is signed in to no Account, and signs in with Google's button for the client `google_client_id`.
 */
export interface SignedOut {
  readonly kind: "signed_out";
  readonly google_client_id: string;
}

/** @public
 * Signs in with the ID token Google's sign-in button gave the Phone.
 */
export interface SignIn {
  readonly kind: "sign_in";
  readonly google_id_token: string;
}

/** @public
 * Signs out, so the mark `sign_in` works nowhere any more.
 */
export interface SignOut {
  readonly kind: "sign_out";
  readonly sign_in: string;
}

/** @public
 * Makes a Group named `name`, as typed, with the Account its only Member.
 */
export interface MakeGroup {
  readonly kind: "make_group";
  readonly sign_in: string;
  readonly name: string;
}

/** @public
 * The new Group.
 */
export interface GroupMade {
  readonly kind: "group_made";
  readonly group: Group;
}

/** @public
 * Makes the Account a Member of the Group whose session has the Guests' key `guest_key`, while the session runs or just
 * after it ends.
 */
export interface BecomeAMember {
  readonly kind: "become_a_member";
  readonly sign_in: string;
  readonly guest_key: string;
}

/** @public
 * The Account is a Member of `group`, now or already.
 */
export interface BecameAMember {
  readonly kind: "became_a_member";
  readonly group: Group;
}

/** @public
 * The Account didn't become a Member, with `why` in words for the Guest.
 */
export interface MembershipRefused {
  readonly kind: "membership_refused";
  readonly why: string;
}

/** @public
 * Buys the Credits of the offer at the place `offer`, from 0, among those the Account was shown.
 */
export interface Buy {
  readonly kind: "buy";
  readonly sign_in: string;
  readonly offer: number;
}

/** @public
 * The Phone pays on Stripe's Checkout page at `address`, which comes back to the Phone page.
 */
export interface CheckoutOpened {
  readonly kind: "checkout_opened";
  readonly address: string;
}

/** @public
 * Pays all the Account's unused bought Credits back to the cards they were bought with.
 */
export interface Refund {
  readonly kind: "refund";
  readonly sign_in: string;
}

/** @public
 * Nothing was refunded or deleted, as a session the Account hosts may still cost it Credits.
 */
export interface EndSessionFirst {
  readonly kind: "end_session_first";
}

/** @public
 * Deletes the Account, refunding its unused bought Credits.
 */
export interface DeleteAccount {
  readonly kind: "delete_account";
  readonly sign_in: string;
}

/** @public
 * Starts a session for the Group `group`, or joins the one it has. `host_key` is new, made by the page for this start
 * alone, so the page can follow, end and get into it though no answer comes.
 */
export interface StartSession {
  readonly kind: "start_session";
  readonly sign_in: string;
  readonly group: number;
  readonly host_key: string;
}

/** @public
 * The session a Phone starts, waits for or is in, held for the Group named `group_name`. `hosting` it, the Phone gets in
 * with the Host key it made, else with `guest_key`, which is all an Invite link carries, and works from the first moment.
 */
export interface YourSession {
  readonly kind: "your_session";
  readonly hosting: boolean;
  readonly guest_key: string;
  readonly group_name: string;
}

/** @public
 * Nothing was started, as many sessions as may run at once already do.
 */
export interface AllRoomsBusy {
  readonly kind: "all_rooms_busy";
}

/** @public
 * How the start of the session with the Host or Guests' key `key` goes. A page that lost its session asks it too.
 */
export interface FollowStart {
  readonly kind: "follow_start";
  readonly key: string;
}

/** @public
 * The session is starting, `elapsed_seconds` into the `expected_seconds` that recent starts took.
 */
export interface OnItsWay {
  readonly kind: "on_its_way";
  readonly session: YourSession;
  readonly stage: StartStage;
  readonly elapsed_seconds: number;
  readonly expected_seconds: number;
}

/** @public */
export type StartStage = "renting" | "setting_up";

/** @public
 * The session can be reached at its Session address, `address`, and lets the Phone in with its key.
 */
export interface Ready {
  readonly kind: "ready";
  readonly session: YourSession;
  readonly address: string;
}

/** @public
 * The session never started, with `why` in words for the Host.
 */
export interface StartFailed {
  readonly kind: "start_failed";
  readonly why: string;
}

/** @public
 * No session starting or live has the key. `may_join` says that one it did let Guests into ended just now, so they may
 * still become Members with it.
 */
export interface SessionOver {
  readonly kind: "session_over";
  readonly may_join: boolean;
}

/** @public
 * Ends the session with the Host key `host_key` for everyone, or its start.
 */
export interface EndOrCancel {
  readonly kind: "end_or_cancel";
  readonly host_key: string;
}

/** @public
 * No session with that Host key costs its Host any more, or ever did.
 */
export interface BillingStopped {
  readonly kind: "billing_stopped";
}

/** @public
 * The Receipt of the session with the Host key `host_key`, there from moments after it ends.
 */
export interface SeeReceipt {
  readonly kind: "see_receipt";
  readonly host_key: string;
}

/** @public
 * No ended session known has that Host key.
 */
export interface NoReceiptYet {
  readonly kind: "no_receipt_yet";
}

// What the fields of each record read hold.
const records: Records = {
  see_account: {"sign_in": {"orNone": "text"}},
  account_shown: {"sign_in": "text", "groups": {"list": {"records": ["group"]}}, "credits": "text", "refundable": {"orNone": "text"}, "refunded": {"orNone": "text"}, "receipts": {"list": {"records": ["receipt"]}}, "buy_offers": {"list": {"records": ["buy_offer"]}}, "buy_terms": "text"},
  group: {"id": "whole number", "name": "text"},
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
  buy: {"sign_in": "text", "offer": "whole number"},
  checkout_opened: {"address": "text"},
  refund: {"sign_in": "text"},
  end_session_first: {},
  delete_account: {"sign_in": "text"},
  start_session: {"sign_in": "text", "group": "whole number", "host_key": "text"},
  your_session: {"hosting": "yes or no", "guest_key": "text", "group_name": "text"},
  all_rooms_busy: {},
  follow_start: {"key": "text"},
  on_its_way: {"session": {"records": ["your_session"]}, "stage": {"words": ["renting", "setting_up"]}, "elapsed_seconds": "whole number", "expected_seconds": "whole number"},
  ready: {"session": {"records": ["your_session"]}, "address": "text"},
  start_failed: {"why": "text"},
  session_over: {"may_join": "yes or no"},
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
    "answers": oneOf<YourSession | AllRoomsBusy | SignedOut>(records, ["your_session", "all_rooms_busy", "signed_out"]),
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
