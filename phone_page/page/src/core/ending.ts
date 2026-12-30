import type { Receipt } from "../wire/front_desk_asks";
import { type AnswerHandlers, ASKED_AGAIN_AFTER_SECONDS, asking, askingLater } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, placeIn } from "./held";
import { forgetting } from "./kept";
import { micWanted } from "./mic";
import type { Hosted, Place, PlaceOf } from "./place";
import { hostsKey } from "./place";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { askingToEnd, atStart, cancelling } from "./start";
import { assertShowing, type Effect, type Handlers, type Step, unchanged } from "./step";

export const endingHandlers: Handlers<EndingHappening> = {
  end_confirmed: (place) => {
    assertShowing(place, "in_session");
    if (!place.session.hosting) {
      throw new Error("The page got End session, but isn't the Host's");
    }
    const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
    const ended = sessionEnded(place, true);
    return { place: ended.place, effects: [askingToEnd(hostsKey(place)), telling, ...ended.effects] };
  },
  receipt_slow: (place) =>
    place.kind === "session_ended" && place.was.kind === "hosted" && place.was.receipt === "preparing"
      ? { place: { ...place, was: { ...place.was, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  start_another_tapped: (place) => {
    assertShowing(place, "session_ended");
    const { speaks, was } = place;
    if (was.kind !== "hosted") {
      return { place: atStart({ speaks, problem: null }), effects: [{ kind: "leave_invite" }] };
    }
    return cameOf(was) === null
      ? cancelling(speaks, hostsKey(place))
      : { place: atStart({ speaks, problem: null }), effects: [] };
  },
};

export const endingAnswers: AnswerHandlers<"see_receipt", Place, Step> = {
  see_receipt: (place, answer, { asked }) => {
    if (place.kind !== "session_ended" || place.was.kind !== "hosted") {
      return unchanged(place);
    }
    if (answer?.kind === "receipt") {
      return {
        place: { ...place, was: { ...place.was, receipt: answer } },
        effects: [forgetting(asked.host_key)],
      };
    }
    const after = answer === null ? ASKED_AGAIN_AFTER_SECONDS : RECEIPT_ASKED_AGAIN_AFTER_SECONDS;
    return { place, effects: [askingLater(asked, after)] };
  },
};

const RECEIPT_ASKED_AGAIN_AFTER_SECONDS = 0.5;

const RECEIPT_SLOW_AFTER_SECONDS = 10;

export function sessionEnded(place: PlaceOf<"in_session">, endedHere: boolean): Step {
  const { key, session, speaks, conversation } = place;
  const wasIn = { guestKey: session.guest_key, conversation };
  const receiptAsks: readonly Effect[] = [
    asking({ kind: "see_receipt", host_key: hostsKey(place) }),
    { kind: "later", seconds: RECEIPT_SLOW_AFTER_SECONDS, happening: { kind: "receipt_slow" } },
  ];
  return {
    place: {
      kind: "session_ended",
      key,
      speaks,
      was: session.hosting
        ? { ...wasIn, kind: "hosted", endedHere, receipt: "preparing" }
        : { ...wasIn, kind: "visited" },
    },
    effects: [...lettingGoOf(place), ...(session.hosting ? receiptAsks : [forgetting(key)])],
  };
}

export function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

export type ReceiptToldShown =
  | { readonly stage: "preparing" | "slow"; readonly says: string }
  | { readonly stage: "come"; readonly says: string; readonly came: ReceiptShown };

interface EndedShown {
  readonly line: string;
  readonly receipt: ReceiptToldShown | null;
}

export function endedShown(page: PageHeld, read: boolean, time: TimeShown): EndedShown {
  const { was } = placeIn(page, "session_ended");
  switch (was.kind) {
    case "unseen":
      return { line: ENDED_LINES[was.notStarted ?? "started"], receipt: null };
    case "visited":
      return { line: ENDED_LINE, receipt: null };
    case "hosted": {
      const told: Hosted = read || cameOf(was) === null ? was : { ...was, receipt: "preparing" };
      const ending = told.endedHere && cameOf(told) === null;
      return { line: ending ? "Ending the session." : ENDED_LINE, receipt: receiptTold(told, time) };
    }
  }
}

function receiptTold({ endedHere, receipt }: Hosted, time: TimeShown): ReceiptToldShown {
  if (typeof receipt === "object") {
    const says = receipt.out_of_credits ? "Your Credits ran out. Here's your receipt." : "Here's your receipt.";
    return { stage: "come", says, came: receiptShown(receipt, time) };
  }
  switch (receipt) {
    case "preparing":
      return { stage: "preparing", says: "Preparing your receipt." };
    case "slow":
      return {
        stage: "slow",
        says: endedHere
          ? "This is taking longer than usual. Keep this page open until the session has ended."
          : "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.",
      };
  }
}

const cameOf = ({ receipt }: Hosted): Receipt | null => (typeof receipt === "string" ? null : receipt);

export const ENDED_LINE = "The session has ended.";

const ENDED_LINES = {
  started: ENDED_LINE,
  ended: "The Host ended the session before it started. They can start another.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
