// One step of the Phone page, and what every part of the core makes its steps with.
import { type Arrived, audioPath, type FromPhone, type FromRecorder, textPath } from "../world/session_messages";
import type { AskEffect } from "./front_desk";
import type { KeepEffect } from "./kept";
import type { Place, PlaceOf } from "./place";
import type { SignIn } from "./sign_in";
import type { Happening } from "./whole_page";

/** One of the page's Phone connections, by name. */
export type Connection = "text" | "audio";

/** The place the page shows next, and what the page does, in this order. */
export interface Step {
  readonly place: Place;
  readonly effects: readonly Effect[];
}

/** What a part of the place does on each of the happenings `Each`, given how the page is signed in. */
export type Handlers<Each extends { readonly kind: string }> = {
  readonly [Kind in Each["kind"]]: (
    place: Place,
    happening: Extract<Each, { readonly kind: Kind }>,
    signIn: SignIn,
  ) => Step;
};

/** @public Something the page does. */
export type Effect =
  // Its answer comes back as front_desk_answered. As it asks to buy, it opens a tab for Stripe's Checkout page.
  | AskEffect
  // Come back as `happening`.
  | { readonly kind: "later"; readonly seconds: number; readonly happening: Happening }
  | KeepEffect
  // Take the Invite link off the page's address. A page loaded again then opens on what the browser keeps for it.
  | { readonly kind: "leave_invite" }
  // Show Stripe's Checkout page in the tab opened for it, so the page, and any session in it, stays.
  | { readonly kind: "open_checkout"; readonly address: string }
  // Close that tab, as no Checkout page came to show in it.
  | { readonly kind: "close_checkout" }
  // Connect to the session, saying `first` once open. Each message comes back as message_arrived, and the close as
  // connection_closed. It closes if it isn't open `within` seconds.
  | {
      readonly kind: "connect";
      readonly connection: "text";
      readonly within: number;
      readonly address: string;
      readonly first: Arrived;
    }
  // Ask for the mic and connect, then come back as recorder_started; or as recorder_failed, with the mic let go, as when
  // it isn't connected `within` seconds of getting the mic. From then on each stretch heard comes back as mic_heard, each
  // message as recorder_message_arrived, the phone stopping the mic as recorder_stopped, and the close as connection_closed.
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly within: number;
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: FromRecorder }
  | { readonly kind: "tell_session"; readonly connection: "text"; readonly message: FromPhone }
  // Send `frame`, what the mic heard, as the session takes it.
  | { readonly kind: "send_audio"; readonly connection: "audio"; readonly frame: ArrayBuffer }
  // Let go of a connection, open or opening, and with the audio one the mic. Nothing more comes back from it.
  | { readonly kind: "let_go"; readonly connection: Connection }
  // Copy `text`, then come back as link_copied. A page that may not copy does nothing.
  | { readonly kind: "copy"; readonly text: string }
  // Open the phone's share sheet. Nothing comes back. A page that may not share does nothing.
  | { readonly kind: "share"; readonly link: string };

/** The page goes on showing `place` and does nothing. */
export function unchanged(place: Place): Step {
  return { place, effects: [] };
}

/** The address of `connection` to the session at the Session address `sessionAddress`. */
export function connectionAddress(connection: Connection, sessionAddress: string): string {
  const address = new URL({ text: textPath, audio: audioPath }[connection], sessionAddress);
  // It is a WebSocket, secure when the Session address is.
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

/** A happening for `kind` is a bug on any other place. */
export function assertShowing<Kind extends Place["kind"]>(place: Place, kind: Kind): asserts place is PlaceOf<Kind> {
  if (place.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while showing ${place.kind}`);
  }
}
