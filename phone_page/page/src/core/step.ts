import type { SignedOut } from "../wire/front_desk_asks";
import type { ByKind } from "../wire/read";
import { type Arrived, AUDIO_PATH, type FromPhone, type TappedToRecord, TEXT_PATH } from "../wire/session_messages";
import type { AnswerHandlers, AskEffect, AskName } from "./front_desk";
import type { Connection, Happening } from "./happening";
import type { KeepEffect } from "./kept";
import type { Place, PlaceOf } from "./place";
import type { SignedIn, SignInState } from "./sign_in";

export interface Step {
  readonly place: Place;
  readonly effects: readonly Effect[];
}

export type Handlers<Each extends { readonly kind: string }> = {
  readonly [Kind in keyof ByKind<Each>]: (place: Place, happening: ByKind<Each>[Kind], signIn: SignInState) => Step;
};

export interface SignInStep {
  readonly signIn: SignInState;
  readonly effects: readonly Effect[];
}

export type SignInHandlers<Each extends { readonly kind: string }> = {
  readonly [Kind in keyof ByKind<Each>]: (signIn: SignInState, happening: ByKind<Each>[Kind]) => SignInStep;
};

export type SignInAnswers<Name extends AskName> = AnswerHandlers<Name, SignInState, SignInStep, SignedOut>;

export type Effect =
  | AskEffect
  | { readonly kind: "later"; readonly seconds: number; readonly happening: Happening }
  | KeepEffect
  | { readonly kind: "leave_link" }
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

export function unchanged(place: Place): Step {
  return { place, effects: [] };
}

export function connectionAddress(connection: Connection, sessionAddress: string): string {
  const address = new URL({ text: TEXT_PATH, audio: AUDIO_PATH }[connection], sessionAddress);
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  return address.toString();
}

export function assertShowing<Kind extends Place["kind"]>(place: Place, kind: Kind): asserts place is PlaceOf<Kind> {
  if (place.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while showing ${place.kind}`);
  }
}

export function signedIn<Rest extends readonly unknown[]>(
  then: (account: SignedIn, ...rest: Rest) => SignInStep,
): (signIn: SignInState, ...rest: Rest) => SignInStep {
  return (signIn, ...rest) => {
    if (signIn.kind !== "signed_in") {
      throw new Error(`The page got what comes only while signed in while ${signIn.kind}`);
    }
    return then(signIn, ...rest);
  };
}
