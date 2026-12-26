import type { Receipt } from "../world/front_desk_asks";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, asking } from "./front_desk";
import type { EndingHappening } from "./happening";
import { forgetting } from "./kept";
import { micWanted } from "./mic";
import type { Hosted, Place, PlaceOf } from "./place";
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
    return { place: ended.place, effects: [askingToEnd(place.key), telling, ...ended.effects] };
  },
  receipt_slow: (place) =>
    place.kind === "session_ended" && place.hosted?.receipt === "preparing"
      ? { place: { ...place, hosted: { ...place.hosted, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  start_another_tapped: (place) => {
    assertShowing(place, "session_ended");
    const { speaks, key, hosted } = place;
    if (hosted === null) {
      return { place: atStart(speaks), effects: [{ kind: "leave_invite" }] };
    }
    return cameOf(hosted) === null ? cancelling(speaks, key) : { place: atStart(speaks), effects: [] };
  },
};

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

const RECEIPT_ASKED_AGAIN_AFTER = 0.5;

const RECEIPT_SLOW_AFTER = 10;

export function sessionEnded(place: PlaceOf<"in_session">, endedHere: boolean): Step {
  const { key, session, speaks, conversation } = place;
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
      notStarted: null,
      wasIn: { session, conversation },
    },
    effects: [...lettingGoOf(place), ...(session.hosting ? receiptAsks : [forgetting(key)])],
  };
}

export function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

export type ReceiptTold =
  | { readonly stage: "preparing" | "slow"; readonly says: string }
  | { readonly stage: "come"; readonly says: string; readonly came: Receipt };

interface EndedShown {
  readonly line: string;
  readonly receipt: ReceiptTold | null;
}

export function endedShown(place: PlaceOf<"session_ended">, read: boolean): EndedShown {
  const { notStarted } = place;
  const hosted: Hosted | null =
    read || place.hosted === null || cameOf(place.hosted) === null
      ? place.hosted
      : { ...place.hosted, receipt: "preparing" };
  return {
    line:
      hosted?.endedHere === true && cameOf(hosted) === null
        ? "Ending the session."
        : ENDED_LINES[notStarted ?? "started"],
    receipt: hosted === null ? null : receiptTold(hosted),
  };
}

function receiptTold({ endedHere, receipt }: Hosted): ReceiptTold {
  if (typeof receipt === "object") {
    const says = receipt.out_of_credits ? "Your Credits ran out. Here's your receipt." : "Here's your receipt.";
    return { stage: "come", says, came: receipt };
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

export const endedLine = "The session has ended.";

const ENDED_LINES = {
  started: endedLine,
  ended: "The Host ended the session before it started. They can start another.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
