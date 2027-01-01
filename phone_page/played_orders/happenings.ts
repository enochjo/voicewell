import { type AskName, answerIn } from "../page/src/core/front_desk";
import type { Happening } from "../page/src/core/happening";

const WHO_DOES: Readonly<Record<Happening["kind"], "the person" | "the world">> = {
  message_arrived: "the world",
  front_desk_answered: "the world",
  speaks_chosen: "the person",
  panel_tapped: "the person",
  account_row_tapped: "the person",
  cards_tapped: "the person",
  group_chosen: "the person",
  removal_tapped: "the person",
  elsewhere_tapped: "the person",
  start_tapped: "the person",
  cancel_tapped: "the person",
  still_unanswered: "the world",
  join_tapped: "the person",
  invited_languages_tapped: "the person",
  connection_closed: "the world",
  recorder_started: "the world",
  recorder_failed: "the world",
  recorder_stopped: "the world",
  mic_heard: "the world",
  mic_tapped: "the person",
  just_corrected_over: "the world",
  circle_tapped: "the person",
  bubble_tapped: "the person",
  remember_tapped: "the person",
  name_saved: "the person",
  menu_pulled: "the person",
  veil_tapped: "the person",
  menu_row_tapped: "the person",
  buy_credits_tapped: "the person",
  copy_link_tapped: "the person",
  share_link_tapped: "the person",
  link_not_shared: "the world",
  link_copied: "the world",
  link_not_copied: "the world",
  copied_over: "the world",
  end_confirmed: "the person",
  receipt_slow: "the world",
  done_tapped: "the person",
  become_member_tapped: "the person",
  sign_in_unanswered: "the world",
  google_button_failed: "the world",
  google_again_tapped: "the person",
  google_signed_in: "the person",
  sign_out_tapped: "the person",
  buy_tapped: "the person",
  refund_tapped: "the person",
  delete_account_tapped: "the person",
  own_voice_tapped: "the person",
  model_size_chosen: "the person",
  group_named: "the person",
};

export const EVERY_HAPPENING: readonly string[] = Object.keys(WHO_DOES);

export const isTheirs = ({ kind }: Happening): boolean => WHO_DOES[kind] === "the person";

export const isAnswerTo = (happening: Happening, asked: AskName) =>
  happening.kind === "front_desk_answered" && happening.asked.kind === asked;

export const answerTo = (happening: Extract<Happening, { readonly kind: "front_desk_answered" }>) =>
  answerIn(happening.asked.kind, happening.text);
