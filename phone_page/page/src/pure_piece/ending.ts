// A session's end: ending it, what Voicewell then says, and asking for the Host's Receipt.
import { markHeader } from "../world/phone_link";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, type AskEffect, asking } from "./front_desk";
import { atStart, micWanted, type Place, type PlaceOf } from "./place";
import type { Receipt } from "./receipt";
import { assertShowing, type Effect, type Handlers, type Step, unchanged } from "./step";

/** Something that happened as a session ends. */
export type EndingHappening =
  // The Host confirmed that the session ends for everyone.
  | { readonly kind: "end_confirmed" }
  // The Host tapped Cancel while the session starts.
  | { readonly kind: "cancel_tapped" }
  // The time has come to say so if the Host's Receipt has yet to come.
  | { readonly kind: "receipt_slow" }
  // The person tapped the way on to Start from a session that has ended.
  | { readonly kind: "start_another_tapped" };

/** What the page does on each. */
export const endingHandlers: Handlers<EndingHappening> = {
  // The page's connection may be dead with nothing yet to show it, so it says at once that the session is ending. It tells
  // the session, which is quickest, and asks the Front desk, which it asks again until it hears that billing stops.
  end_confirmed: (place) => {
    assertShowing(place, "in_session");
    if (!place.hosting) {
      throw new Error("The page got End session, but isn't the Host's");
    }
    const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
    const ended = sessionEnded(place, true);
    return { place: ended.place, effects: [askingToEnd(place.mark), telling, ...ended.effects] };
  },
  // The Front desk stops the start, and its billing.
  cancel_tapped: (place) => {
    if ((place.kind !== "starting_up" && place.kind !== "joining") || !cancellable(place)) {
      throw new Error(`The person tapped Cancel while showing ${place.kind}, which isn't a start they host`);
    }
    const cancelled = cancelling(place.speaks, place.mark);
    const letGo = place.kind === "joining" ? lettingGoOf(place) : [];
    return { place: cancelled.place, effects: [...letGo, ...cancelled.effects] };
  },
  receipt_slow: (place) =>
    place.kind === "session_ended" && place.hosted?.receipt === "preparing"
      ? { place: { ...place, hosted: { ...place.hosted, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  // With no Receipt yet, the Front desk may still think the session is live, and a new start for its Group would join it.
  // Asked to end it, the Front desk says when that is past.
  start_another_tapped: (place) => {
    assertShowing(place, "session_ended");
    const { speaks, hosted } = place;
    return hosted === null || cameOf(hosted) !== null
      ? { place: atStart(speaks), effects: [] }
      : cancelling(speaks, hosted.mark);
  },
};

/** What the page does on each answer. */
export const endingAnswers: AnswerHandlers<"end_start" | "session_receipt", Place, Step> = {
  // Any answer means billing stops. With none it is asked again, wherever the page has gone since.
  end_start: (place, answer, { headers }) => {
    if (answer === null) {
      return { place, effects: [asking("end_start", headers, ASKED_AGAIN_AFTER)] };
    }
    return place.kind === "start" && place.cancelling === headers[markHeader]
      ? { place: { ...place, cancelling: null }, effects: [] }
      : unchanged(place);
  },
  session_receipt: (place, answer, { headers }) => {
    if (place.kind !== "session_ended" || place.hosted === null) {
      return unchanged(place);
    }
    if (answer?.kind === "receipt_kept") {
      return { place: { ...place, hosted: { ...place.hosted, receipt: answer.receipt } }, effects: [] };
    }
    const after = answer === null ? ASKED_AGAIN_AFTER : RECEIPT_ASKED_AGAIN_AFTER;
    return { place, effects: [asking("session_receipt", headers, after)] };
  },
};

// Start, starting nothing until the Front desk says that the start or session with `mark` is ending.
function cancelling(speaks: string | null, mark: string): Step {
  return { place: { ...atStart(speaks), cancelling: mark }, effects: [askingToEnd(mark)] };
}

/** Asking the Front desk to end the start or session with the Host mark `mark`. */
export function askingToEnd(mark: string): AskEffect<"end_start"> {
  return asking("end_start", { [markHeader]: mark });
}

/** Whether `place` waits on a start its Host may cancel. Getting back into a session isn't one, as others may be in it. */
export function cancellable(place: Place): boolean {
  return (place.kind === "starting_up" || place.kind === "joining") && place.hosting && place.lost === null;
}

// How long the page waits, in seconds, before asking again for a Receipt that isn't there yet. Guessed: short enough that
// it is there once the reader has read that it is being prepared.
const RECEIPT_ASKED_AGAIN_AFTER = 0.5;

// How long, in seconds, the Host waits on a Receipt before the page says it is slow. Guessed: one nearly always comes
// within a second or two of the end.
const RECEIPT_SLOW_AFTER = 10;

/** The session on `place` is over, or its Host `endedHere`: the page lets go of it, and the Host's asks for its Receipt. */
export function sessionEnded(place: PlaceOf<"in_session">, endedHere: boolean): Step {
  const { hosting, mark, speaks, membership, conversation, inviting } = place;
  const receiptAsks: readonly Effect[] = [
    asking("session_receipt", { [markHeader]: mark }),
    { kind: "later", seconds: RECEIPT_SLOW_AFTER, happening: { kind: "receipt_slow" } },
  ];
  return {
    place: {
      kind: "session_ended",
      speaks,
      hosted: hosting ? { mark, endedHere, receipt: "preparing" } : null,
      membership,
      notStarted: null,
      conversation,
      inviting,
    },
    effects: [...lettingGoOf(place), ...(hosting ? receiptAsks : [])],
  };
}

/** Letting go of every connection the page on `place` has or is opening, and of the mic. */
export function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

/** What Voicewell says last. */
export interface EndedShown {
  readonly line: string;
  // What the Host is told of the Receipt, and the Receipt once it came; null for a Guest.
  readonly receipt: {
    readonly stage: "preparing" | "slow" | "come";
    readonly says: string;
    readonly came: Receipt | null;
  } | null;
  // What its button offers, or null for no button.
  readonly offers: "start_another" | "become_a_member" | null;
}

/** @public What Voicewell says last on `place`. Until it has been `read` that the Receipt is being prepared, one that has come
 * waits. */
export function endedShown(place: PlaceOf<"session_ended">, read: boolean): EndedShown {
  const { membership, notStarted } = place;
  const hosted: Hosted | null =
    read || place.hosted === null || cameOf(place.hosted) === null
      ? place.hosted
      : { ...place.hosted, receipt: "preparing" };
  return {
    line: hosted?.endedHere && cameOf(hosted) === null ? "Ending the session." : ENDED_LINES[notStarted ?? "started"],
    receipt: hosted === null ? null : receiptTold(hosted),
    offers: hosted !== null ? "start_another" : membership !== null ? "become_a_member" : null,
  };
}

// What the Host is told of the Receipt as `hosted` holds it.
function receiptTold({ endedHere, receipt }: Hosted): EndedShown["receipt"] {
  if (typeof receipt === "object") {
    const says = receipt.out_of_credits ? "Your Credits ran out. Here's your receipt." : "Here's your receipt.";
    return { stage: "come", says, came: receipt };
  }
  switch (receipt) {
    case "preparing":
      return { stage: "preparing", says: "Preparing your receipt.", came: null };
    case "slow":
      return {
        stage: "slow",
        // A closed page stops trying to reach the Front desk, and the session would go on costing.
        says: endedHere
          ? "This is taking longer than usual. Keep this page open until the session has ended."
          : "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.",
        came: null,
      };
  }
}

type Hosted = NonNullable<PlaceOf<"session_ended">["hosted"]>;

// The Receipt, once it has come.
const cameOf = ({ receipt }: Hosted): Receipt | null => (typeof receipt === "string" ? null : receipt);

/** What Voicewell says of a session that has ended. */
export const endedLine = "The session has ended.";

// By why the session never started, or "started".
const ENDED_LINES = {
  started: endedLine,
  ended: "The Host ended the session before it started. They can start another.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
