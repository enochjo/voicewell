import { type Arrived, AUDIO_PATH, type FromPhone, type TappedToRecord, TEXT_PATH } from "../wire/session_messages";
import type { AskEffect, Asked } from "./front_desk";
import type { Connection, Due } from "./happening";
import type { KeepEffect } from "./kept";

export type Effect =
  | AskEffect
  | { readonly kind: "later"; readonly seconds: number; readonly happening: Due }
  | KeepEffect
  | { readonly kind: "leave_invite" }
  | { readonly kind: "begin_checkout" }
  | { readonly kind: "open_checkout"; readonly address: string }
  | { readonly kind: "close_checkout" }
  | {
      readonly kind: "connect";
      readonly connection: "text";
      readonly address: string;
      readonly first: Arrived;
    }
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: TappedToRecord }
  | { readonly kind: "tell_session"; readonly connection: "text"; readonly message: FromPhone }
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer }
  | { readonly kind: "let_go"; readonly connection: Connection }
  | { readonly kind: "copy"; readonly text: string }
  | { readonly kind: "share"; readonly link: string };

export const askingLater = (asked: Asked, seconds: number): Effect => ({
  kind: "later",
  seconds,
  happening: { kind: "time_to_ask", asked },
});

export function connectionAddress(connection: Connection, sessionAddress: string): string {
  const address = new URL({ text: TEXT_PATH, audio: AUDIO_PATH }[connection], sessionAddress);
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}
