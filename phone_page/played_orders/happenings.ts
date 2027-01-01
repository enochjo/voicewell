import { type AskName, answerIn } from "../page/src/core/front_desk";
import type { Happening } from "../page/src/core/happening";

const WHAT_HAPPENS = {
  message_arrived: "comes to them",
  front_desk_answered: "comes to them",
  speaks_chosen: "they do",
  panel_tapped: "they open or shut",
  account_row_tapped: "they open or shut",
  cards_tapped: "they open or shut",
  group_chosen: "they do",
  removal_tapped: "they do",
  elsewhere_tapped: "they open or shut",
  start_tapped: "they do",
  cancel_tapped: "they do",
  still_unanswered: "comes to them",
  join_tapped: "they do",
  invited_languages_tapped: "they open or shut",
  connection_closed: "comes to them",
  recorder_started: "comes to them",
  recorder_failed: "comes to them",
  recorder_stopped: "comes to them",
  mic_heard: "comes to them",
  mic_tapped: "they do",
  just_corrected_over: "comes to them",
  circle_tapped: "they open or shut",
  bubble_tapped: "they open or shut",
  remember_tapped: "they do",
  name_saved: "they do",
  menu_pulled: "they open or shut",
  veil_tapped: "they open or shut",
  menu_row_tapped: "they open or shut",
  buy_credits_tapped: "they open or shut",
  copy_link_tapped: "they do",
  share_link_tapped: "they do",
  link_not_shared: "comes to them",
  link_copied: "comes to them",
  link_not_copied: "comes to them",
  copied_over: "comes to them",
  end_confirmed: "they do",
  receipt_slow: "comes to them",
  done_tapped: "they do",
  become_member_tapped: "they do",
  sign_in_unanswered: "comes to them",
  google_button_failed: "comes to them",
  google_again_tapped: "they do",
  google_signed_in: "they do",
  sign_out_tapped: "they do",
  buy_tapped: "they do",
  refund_tapped: "they do",
  delete_account_tapped: "they do",
  own_voice_tapped: "they do",
  model_size_chosen: "they do",
  group_named: "they do",
} as const satisfies Record<Happening["kind"], "comes to them" | "they do" | "they open or shut">;

type WhatHappens = typeof WHAT_HAPPENS;

export type OpensOrShuts = Extract<
  Happening,
  {
    readonly kind: {
      [Kind in keyof WhatHappens]: WhatHappens[Kind] extends "they open or shut" ? Kind : never;
    }[keyof WhatHappens];
  }
>;

export const EVERY_HAPPENING: readonly string[] = Object.keys(WHAT_HAPPENS);

export const isTheirs = ({ kind }: Happening): boolean => WHAT_HAPPENS[kind] !== "comes to them";

export const opensOrShuts = (happening: Happening): happening is OpensOrShuts =>
  WHAT_HAPPENS[happening.kind] === "they open or shut";

export const isAnswerTo = (happening: Happening, asked: AskName) =>
  happening.kind === "front_desk_answered" && happening.asked.kind === asked;

export const answerTo = (happening: Extract<Happening, { readonly kind: "front_desk_answered" }>) =>
  answerIn(happening.asked.kind, happening.text);
