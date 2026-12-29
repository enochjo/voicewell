import type { AccountId, Group, Member, VoiceInGroup } from "../wire/front_desk_asks";
import type { Language, TurnId } from "../wire/session_messages";
import type { Answered, Asked, SafeToRepeat } from "./front_desk";

export type StartOpen = "groups" | "new_group" | "members" | "languages" | "account";

export type AccountRow = "credits" | "receipt" | "refund" | "voices" | "delete_account";

export type MenuRow = "language" | "mic" | "invite" | "credits" | "end" | "member";

export type Connection = "text" | "audio";

export type Happening = Reported | Heard | Due;

const TOLD: unique symbol = Symbol("only page.tsx says this");

export interface Told {
  readonly [TOLD]: "to core/";
}

export const told: Told = { [TOLD]: "to core/" };

export type Reports = (reported: Reported) => Told;

export type Hears = (heard: Heard | Due) => void;

export type Reported =
  | LanguageHappening
  | StartHappening
  | MembersHappening
  | JoiningReported
  | MicReported
  | ConversationReported
  | MenuHappening
  | InvitationReported
  | EndingReported
  | MembershipHappening
  | SignInReported
  | AccountHappening;

type Saying<Field extends string> = Extract<Reported, Readonly<Record<Field, unknown>>>;

export type OpenedByATap =
  | Saying<"opens">["opens"]
  | Saying<"row">["row"]
  | Saying<"account">["account"]
  | Saying<"voice">["voice"];

type Heard = ToldHappening | Answered | JoiningHeard | MicHeard | InvitationHeard | SignInHeard;

export type Due = AskDue | JoiningDue | ConversationDue | InvitationDue | EndingDue | SignInDue;

export type PlaceHappening =
  | AskDue
  | LanguageHappening
  | StartHappening
  | MembersHappening
  | JoiningHappening
  | MicHappening
  | ConversationHappening
  | MenuHappening
  | InvitationHappening
  | EndingHappening
  | MembershipHappening;

interface ToldHappening {
  readonly kind: "message_arrived";
  readonly text: string;
}

export interface AskDue {
  readonly kind: "time_to_ask";
  readonly asked: Asked<SafeToRepeat>;
}

export interface LanguageHappening {
  readonly kind: "speaks_chosen";
  readonly language: Language;
}

export type StartHappening =
  | { readonly kind: "panel_tapped"; readonly opens: StartOpen }
  | { readonly kind: "account_row_tapped"; readonly row: AccountRow }
  | GroupChosen;

export type MembersHappening =
  | { readonly kind: "member_tapped"; readonly account: AccountId }
  | { readonly kind: "remove_member_tapped"; readonly member: Member };

export type JoiningHappening = JoiningReported | JoiningHeard | JoiningDue;

type JoiningReported =
  | { readonly kind: "start_tapped"; readonly key: string; readonly at: number }
  | { readonly kind: "cancel_tapped" }
  | { readonly kind: "join_tapped"; readonly mic: boolean }
  | { readonly kind: "invited_languages_tapped" };

interface JoiningHeard {
  readonly kind: "connection_closed";
}

interface JoiningDue {
  readonly kind: "still_unanswered";
}

export type MicHappening = MicReported | MicHeard;

type MicReported = { readonly kind: "mic_tapped" } | { readonly kind: "turn_on_mic_tapped" };

type MicHeard =
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  | { readonly kind: "recorder_failed"; readonly why: "not_allowed" | "failed" }
  | { readonly kind: "recorder_stopped" }
  | { readonly kind: "mic_heard"; readonly samples: Float32Array };

export type ConversationHappening = ConversationReported | ConversationDue;

type ConversationReported =
  | { readonly kind: "circle_tapped"; readonly bubble: TurnId }
  | { readonly kind: "bubble_tapped"; readonly bubble: TurnId }
  | { readonly kind: "remember_tapped" }
  | { readonly kind: "name_saved"; readonly name: string };

interface ConversationDue {
  readonly kind: "just_corrected_over";
  readonly correction: number;
}

export type MenuHappening =
  | { readonly kind: "menu_pulled"; readonly out: boolean }
  | { readonly kind: "menu_tab_tapped" }
  | { readonly kind: "veil_tapped" }
  | { readonly kind: "menu_row_tapped"; readonly row: MenuRow }
  | { readonly kind: "menu_button_tapped"; readonly opens: MenuRow };

export type InvitationHappening = InvitationReported | InvitationHeard | InvitationDue;

type InvitationReported =
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  | { readonly kind: "share_link_tapped"; readonly link: string };

type InvitationHeard =
  | { readonly kind: "link_not_shared"; readonly link: string }
  | { readonly kind: "link_copied" }
  | { readonly kind: "link_not_copied" };

interface InvitationDue {
  readonly kind: "copied_over";
}

export type EndingHappening = EndingReported | EndingDue;

type EndingReported = { readonly kind: "end_confirmed" } | { readonly kind: "start_another_tapped" };

type EndingDue = { readonly kind: "preparing_read" } | { readonly kind: "receipt_slow" };

export interface MembershipHappening {
  readonly kind: "become_member_tapped";
}

export type SignInHappening = SignInReported | SignInHeard | SignInDue | AccountHappening;

type SignInReported = { readonly kind: "google_again_tapped" } | { readonly kind: "sign_out_tapped" };

type SignInHeard =
  | { readonly kind: "google_button_failed" }
  | { readonly kind: "google_signed_in"; readonly idToken: string };

interface SignInDue {
  readonly kind: "sign_in_unanswered";
}

export type AccountHappening =
  | { readonly kind: "buy_tapped"; readonly offer: number }
  | { readonly kind: "refund_tapped" }
  | { readonly kind: "delete_account_tapped" }
  | { readonly kind: "voice_tapped"; readonly voice: VoiceInGroup }
  | { readonly kind: "whose_voice_tapped" }
  | { readonly kind: "delete_voice_tapped" }
  | GroupChosen
  | { readonly kind: "group_named"; readonly name: string };

interface GroupChosen {
  readonly kind: "group_chosen";
  readonly group: Group;
}
