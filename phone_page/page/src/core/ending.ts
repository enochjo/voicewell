// A live session's end: ending it, what Voicewell then says, and asking for the Host's Receipt.
import type { Receipt, YourSession } from "../world/front_desk_asks";
import type { ConversationPart } from "./conversation";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, asking } from "./front_desk";
import { forgetting } from "./kept";
import type { Membership } from "./membership";
import { micWanted } from "./mic";
import type { Place, PlaceOf } from "./place";
import { askingToEnd, atStart, cancelling } from "./start";
import { assertShowing, type Effect, type Handlers, type Step, unchanged } from "./step";

/** The session is over for everyone. */
export interface Ended {
  readonly kind: "session_ended";
  // What got the page into the session: the Host key, or the Guests'.
  readonly key: string;
  readonly speaks: string | null;
  // What the Host's page waits on, null on a Guest's.
  readonly hosted: Hosted | null;
  // Null for one that can't become a Member of its Group, as the Host.
  readonly membership: Membership | null;
  // Why the session never started, on an early Guest's page.
  readonly notStarted: "ended" | "failed" | null;
  // The session as the page last showed it, null on a page that was never in it.
  readonly wasIn: { readonly session: YourSession; readonly conversation: ConversationPart } | null;
}

interface Hosted {
  // Whether its Host ended it on this page. Until its Receipt comes it may go on, as the Front desk may not know.
  readonly endedHere: boolean;
  // Its Receipt, once it came: until then being prepared, or slow, long in coming.
  readonly receipt: "preparing" | "slow" | Receipt;
}

/** Something that happened as a session ends. */
export type EndingHappening =
  // The Host confirmed that the session ends for everyone.
  | { readonly kind: "end_confirmed" }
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
    if (!place.session.hosting) {
      throw new Error("The page got End session, but isn't the Host's");
    }
    const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
    const ended = sessionEnded(place, true);
    return { place: ended.place, effects: [askingToEnd(place.key), telling, ...ended.effects] };
  },
  receipt_slow: (place) =>
    place.kind === "session_ended" && place.hosted?.receipt === "preparing"
      ? { place: { ...place, hosted: { ...place.hosted, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  // With no Receipt yet, the Front desk may still think the session is live, and a new start for its Group would join it.
  // Asked to end it, the Front desk says when that is past.
  start_another_tapped: (place) => {
    assertShowing(place, "session_ended");
    const { speaks, key, hosted } = place;
    if (hosted === null) {
      return { place: atStart(speaks), effects: [{ kind: "leave_invite" }] };
    }
    return cameOf(hosted) === null ? cancelling(speaks, key) : { place: atStart(speaks), effects: [] };
  },
};

/** What the page does on each answer. */
export const endingAnswers: AnswerHandlers<"see_receipt", Place, Step> = {
  see_receipt: (place, answer, asked) => {
    if (place.kind !== "session_ended" || place.hosted === null) {
      return unchanged(place);
    }
    if (answer?.kind === "receipt") {
      return {
        place: { ...place, hosted: { ...place.hosted, receipt: answer } },
        effects: [forgetting(asked.host_key)],
      };
    }
    const after = answer === null ? ASKED_AGAIN_AFTER : RECEIPT_ASKED_AGAIN_AFTER;
    return { place, effects: [asking(asked, after)] };
  },
};

// How long the page waits, in seconds, before asking again for a Receipt that isn't there yet. Guessed: short enough that
// it is there once the reader has read that it is being prepared.
const RECEIPT_ASKED_AGAIN_AFTER = 0.5;

// How long, in seconds, the Host waits on a Receipt before the page says it is slow. Guessed: one nearly always comes
// within a second or two of the end.
const RECEIPT_SLOW_AFTER = 10;

/** The session on `place` is over, or its Host `endedHere`: the page lets go of it, and the Host's asks for its Receipt. */
export function sessionEnded(place: PlaceOf<"in_session">, endedHere: boolean): Step {
  const { key, session, speaks, membership, conversation } = place;
  // The Host's key is kept until the Receipt comes: until then the session may go on, as the Front desk may not know.
  const receiptAsks: readonly Effect[] = [
    asking({ kind: "see_receipt", host_key: key }),
    { kind: "later", seconds: RECEIPT_SLOW_AFTER, happening: { kind: "receipt_slow" } },
  ];
  return {
    place: {
      kind: "session_ended",
      key,
      speaks,
      hosted: session.hosting ? { endedHere, receipt: "preparing" } : null,
      membership,
      notStarted: null,
      wasIn: { session, conversation },
    },
    effects: [...lettingGoOf(place), ...(session.hosting ? receiptAsks : [forgetting(key)])],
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
