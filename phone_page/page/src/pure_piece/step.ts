// One step of the Phone page, and what every part of the pure piece makes its steps with.
import type { FromPhone, FromPhoneOnText } from "../world/phone_link";
import type { AskEffect } from "./front_desk";
import type { Connection, Place, PlaceOf } from "./place";
import type { SignIn } from "./sign_in";
import type { Happening } from "./whole_page";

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
  // Keep the Group and My language of this start in the browser's own storage, for Start to offer next time.
  | { readonly kind: "keep_start"; readonly kept: string }
  // Keep the mark that gets this Phone back into its session there, in place of the last.
  | { readonly kind: "keep_mark"; readonly mark: string }
  // Keep the sign-in mark there, in place of the last; null keeps none.
  | { readonly kind: "keep_sign_in"; readonly mark: string | null }
  // Show Stripe's Checkout page in the tab opened for it, so the page, and any session in it, stays.
  | { readonly kind: "open_checkout"; readonly address: string }
  // Close that tab, as no Checkout page came to show in it.
  | { readonly kind: "close_checkout" }
  // Connect to the session. Each message comes back as message_arrived, and the close as connection_closed. It closes if
  // it isn't open `within` seconds.
  | { readonly kind: "connect"; readonly connection: "text"; readonly within: number; readonly address: string }
  // Ask for the mic and connect, then come back as recorder_started; or as recorder_failed, with the mic let go. From
  // then on each stretch heard comes back as mic_heard, each message as recorder_message_arrived, and the close as
  // connection_closed.
  | {
      readonly kind: "record";
      readonly connection: "audio";
      readonly mic: MediaTrackConstraints;
      readonly address: string;
    }
  | { readonly kind: "tell_session"; readonly connection: "audio"; readonly message: FromPhone }
  | { readonly kind: "tell_session"; readonly connection: "text"; readonly message: FromPhoneOnText }
  // Send one of the Phone link's audio frames.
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

/** A happening for `kind` is a bug on any other place. */
export function assertShowing<Kind extends Place["kind"]>(place: Place, kind: Kind): asserts place is PlaceOf<Kind> {
  if (place.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while showing ${place.kind}`);
  }
}
