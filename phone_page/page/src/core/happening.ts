import type { AccountId, Group, Member, ModelSize, VoiceInGroup } from "../wire/front_desk_asks";
import type { HostKey } from "../wire/keys";
import type { LanguageCode, TurnId } from "../wire/session_messages";
import type { Answered } from "./front_desk";
import type { AccountRow, MenuRow, StartOpen } from "./place";
import type { ModelKind } from "./sign_in";

export type Connection = "text" | "audio";

export type Happening = PlaceHappening | SignInHappening;

export type Happened = (happening: Happening) => void;

export type PlaceHappening =
  | ToldHappening
  | Answered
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

export interface LanguageHappening {
  readonly kind: "speaks_chosen";
  readonly language: LanguageCode;
}

export type StartHappening =
  | { readonly kind: "panel_tapped"; readonly opens: StartOpen }
  | { readonly kind: "account_row_tapped"; readonly row: AccountRow }
  | { readonly kind: "cards_tapped" }
  | GroupChosen;

export type MembersHappening =
  | { readonly kind: "member_tapped"; readonly account: AccountId }
  | { readonly kind: "remove_member_tapped"; readonly member: Member };

export type JoiningHappening =
  | { readonly kind: "start_tapped"; readonly key: HostKey; readonly at: number }
  | { readonly kind: "cancel_tapped" }
  | { readonly kind: "still_unanswered" }
  | { readonly kind: "join_tapped"; readonly mic: boolean }
  | { readonly kind: "invited_languages_tapped" }
  | { readonly kind: "connection_closed"; readonly connection: Connection };

export type MicHappening =
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  | { readonly kind: "recorder_failed"; readonly why: "not_allowed" | "failed" }
  | { readonly kind: "recorder_stopped" }
  | { readonly kind: "mic_heard"; readonly samples: Float32Array }
  | { readonly kind: "mic_tapped" }
  | { readonly kind: "turn_on_mic_tapped" };

export type ConversationHappening =
  | { readonly kind: "just_corrected_over"; readonly correction: number }
  | { readonly kind: "circle_tapped"; readonly bubble: TurnId }
  | { readonly kind: "bubble_tapped"; readonly bubble: TurnId }
  | { readonly kind: "remember_tapped" }
  | { readonly kind: "name_saved"; readonly name: string };

export type MenuHappening =
  | { readonly kind: "menu_pulled"; readonly out: boolean }
  | { readonly kind: "veil_tapped" }
  | { readonly kind: "menu_row_tapped"; readonly row: Exclude<MenuRow, "mic"> }
  | { readonly kind: "buy_credits_tapped" };

export type InvitationHappening =
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  | { readonly kind: "share_link_tapped"; readonly link: string }
  | { readonly kind: "link_not_shared"; readonly link: string }
  | { readonly kind: "link_copied" }
  | { readonly kind: "link_not_copied" }
  | { readonly kind: "copied_over" };

export type EndingHappening =
  | { readonly kind: "end_confirmed" }
  | { readonly kind: "receipt_slow" }
  | { readonly kind: "start_another_tapped" };

export interface MembershipHappening {
  readonly kind: "become_member_tapped";
}

export type SignInHappening =
  | Answered
  | { readonly kind: "sign_in_unanswered" }
  | { readonly kind: "google_button_failed" }
  | { readonly kind: "google_again_tapped" }
  | { readonly kind: "google_signed_in"; readonly idToken: string }
  | { readonly kind: "sign_out_tapped" }
  | AccountHappening;

export type AccountHappening =
  | { readonly kind: "buy_tapped"; readonly offer: number }
  | { readonly kind: "refund_tapped" }
  | { readonly kind: "delete_account_tapped" }
  | { readonly kind: "voice_tapped"; readonly voice: VoiceInGroup }
  | { readonly kind: "whose_voice_tapped" }
  | { readonly kind: "delete_voice_tapped" }
  | GroupChosen
  | { readonly kind: "model_size_chosen"; readonly of: ModelKind; readonly size: ModelSize }
  | { readonly kind: "group_named"; readonly name: string };

interface GroupChosen {
  readonly kind: "group_chosen";
  readonly group: Group;
}
