import { type Arrived, AUDIO_PATH, type FromPhone, type TappedToRecord, TEXT_PATH } from "../wire/session_messages";
import type { AskEffect, Asked, Asks, Replied, SafeToRepeat } from "./front_desk";
import type { AskDue, Connection, Due } from "./happening";
import type { KeepEffect } from "./kept";

interface Later<Happening extends Due> {
  readonly kind: "later";
  readonly seconds: number;
  readonly happening: Happening;
}

interface OpensText {
  readonly kind: "connect";
  readonly connection: "text";
  readonly address: string;
  readonly first: Arrived;
}

interface OpensMic {
  readonly kind: "record";
  readonly connection: "audio";
  readonly mic: MediaTrackConstraints;
  readonly address: string;
}

interface BeginsCheckout {
  readonly kind: "begin_checkout";
}

interface OpensCheckout {
  readonly kind: "open_checkout";
  readonly address: string;
}

export interface TellsSession {
  readonly kind: "tell_session";
  readonly connection: "text";
  readonly message: FromPhone;
}

type TellsOfMic =
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: TappedToRecord }
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer };

type LetsGo = { readonly kind: "let_go"; readonly connection: Connection } | { readonly kind: "close_checkout" };

export type HeldOpen = Connection | "checkout";

export type Opening<Held> = Held extends "text"
  ? OpensText
  : Held extends "audio"
    ? OpensMic
    : Held extends "checkout"
      ? BeginsCheckout
      : never;

export type Telling<Held> = Held extends "text"
  ? TellsSession
  : Held extends "audio"
    ? TellsOfMic
    : Held extends "checkout"
      ? OpensCheckout
      : never;

type Free =
  | KeepEffect
  | Later<Exclude<Due, AskDue>>
  | { readonly kind: "leave_invite" }
  | { readonly kind: "copy"; readonly text: string }
  | { readonly kind: "share"; readonly link: string };

export type Effect = Free | AskEffect | Later<AskDue> | Opening<HeldOpen> | Telling<HeldOpen> | LetsGo;

const ONCE_ANSWERED: unique symbol = Symbol("only core/effect.ts opens this");

interface AsksOnceAnswered {
  readonly [ONCE_ANSWERED]: Later<AskDue>;
}

export type EffectAtAnyTime = Free | Asks<"see_account"> | AsksOnceAnswered;

export type EffectOnEntering = EffectAtAnyTime | Asks<SafeToRepeat> | Later<AskDue>;

export const askingLater = (asked: Asked<SafeToRepeat>, seconds: number): Later<AskDue> => ({
  kind: "later",
  seconds,
  happening: { kind: "time_to_ask", asked },
});

export const askingAgain = ({ asked }: Replied<SafeToRepeat>, seconds: number): AsksOnceAnswered => ({
  [ONCE_ANSWERED]: askingLater(asked, seconds),
});

export const effectOf = (given: Effect | AsksOnceAnswered): Effect =>
  ONCE_ANSWERED in given ? given[ONCE_ANSWERED] : given;

export function lettingGo(held: HeldOpen): LetsGo {
  switch (held) {
    case "text":
    case "audio":
      return { kind: "let_go", connection: held };
    case "checkout":
      return { kind: "close_checkout" };
  }
}

export function connectionAddress(connection: Connection, sessionAddress: string): string {
  const address = new URL({ text: TEXT_PATH, audio: AUDIO_PATH }[connection], sessionAddress);
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}
