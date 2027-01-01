import type { Group, ModelSize, VoiceInGroup } from "../wire/front_desk_asks";
import type { HostKey, SessionKey } from "../wire/keys";
import type { LanguageCode, TurnId } from "../wire/session_messages";
import type { Answered } from "./front_desk";
import type { AccountRow, Copying, OpeningRow, StartOpen } from "./place";
import type { ModelKind, Removable, SignInAwaited } from "./sign_in";

export type Connection = "text" | "audio";

export type Happening = Answered | PlaceHappening | SignInHappening;

export type WaitOver = Extract<Happening, { readonly begunFor: unknown }>;

export type Happened = (happening: Happening) => void;

export type PlaceHappening =
  | ToldHappening
  | LanguageHappening
  | StartHappening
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

type RemovalHappening =
  | { readonly kind: "removal_tapped"; readonly of: Removable }
  | { readonly kind: "elsewhere_tapped" };

export type JoiningHappening =
  | { readonly kind: "start_tapped"; readonly key: HostKey; readonly at: number }
  | { readonly kind: "cancel_tapped" }
  | { readonly kind: "still_unanswered"; readonly begunFor: SessionKey }
  | { readonly kind: "join_tapped" }
  | { readonly kind: "invited_languages_tapped" }
  | { readonly kind: "connection_closed"; readonly connection: Connection };

export type MicHappening =
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  | { readonly kind: "recorder_failed" }
  | { readonly kind: "recorder_stopped" }
  | { readonly kind: "mic_heard"; readonly samples: Float32Array }
  | { readonly kind: "mic_tapped" };

export type ConversationHappening =
  | { readonly kind: "just_corrected_over"; readonly begunFor: number }
  | { readonly kind: "circle_tapped"; readonly bubble: TurnId }
  | { readonly kind: "bubble_tapped"; readonly bubble: TurnId }
  | { readonly kind: "remember_tapped" }
  | { readonly kind: "name_saved"; readonly name: string };

export type MenuHappening =
  | { readonly kind: "menu_pulled"; readonly out: boolean }
  | { readonly kind: "veil_tapped" }
  | { readonly kind: "menu_row_tapped"; readonly row: OpeningRow }
  | { readonly kind: "buy_credits_tapped" };

export type InvitationHappening =
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  | { readonly kind: "share_link_tapped"; readonly link: string }
  | { readonly kind: "link_not_shared"; readonly link: string }
  | { readonly kind: "link_copied" }
  | { readonly kind: "link_not_copied" }
  | { readonly kind: "copied_over"; readonly begunFor: Copying };

export type EndingHappening =
  | { readonly kind: "end_confirmed" }
  | { readonly kind: "receipt_slow"; readonly begunFor: HostKey }
  | { readonly kind: "done_tapped" };

export interface MembershipHappening {
  readonly kind: "become_member_tapped";
}

export type SignInHappening =
  | { readonly kind: "sign_in_unanswered"; readonly begunFor: SignInAwaited }
  | { readonly kind: "google_button_failed" }
  | { readonly kind: "google_again_tapped" }
  | { readonly kind: "google_signed_in"; readonly idToken: string }
  | { readonly kind: "sign_out_tapped" }
  | { readonly kind: "page_seen_again" }
  | AccountAskHappening
  | AccountChoiceHappening;

export type AccountAskHappening =
  | RemovalHappening
  | { readonly kind: "delete_account_tapped"; readonly refundable: string | null }
  | { readonly kind: "own_voice_tapped"; readonly voice: VoiceInGroup }
  | { readonly kind: "group_named"; readonly name: string };

export type AccountChoiceHappening =
  | GroupChosen
  | { readonly kind: "model_size_chosen"; readonly of: ModelKind; readonly size: ModelSize };

interface GroupChosen {
  readonly kind: "group_chosen";
  readonly group: Group;
}
