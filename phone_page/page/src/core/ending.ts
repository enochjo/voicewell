import type { Receipt } from "../wire/front_desk_asks";
import { type AnswerHandlers, ASKED_AGAIN_AFTER_SECONDS, asking, askingLater } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, placeIn } from "./held";
import { forgetting } from "./kept";
import { micWanted } from "./mic";
import type { Hosted, Place, PlaceOf } from "./place";
import { hostKeyOf } from "./place";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { askingToEnd, atStart, cancelling } from "./start";
import { assertShowing, type Effect, type Handlers, type Step, unchanged } from "./step";

export const endingHandlers: Handlers<EndingHappening> = {
  end_confirmed: (place) => {
    assertShowing(place, "in_session");
    const hostKey = hostKeyOf(place.session);
    if (hostKey === null) {
      throw new Error("The page got End session, but isn't the Host's");
    }
    const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
    const ended = sessionEnded(place, true);
    return { place: ended.place, effects: [askingToEnd(hostKey), telling, ...ended.effects] };
  },
  receipt_slow: (place) =>
    place.kind === "session_ended" && place.was.kind === "hosted" && place.was.receipt === "preparing"
      ? { place: { ...place, was: { ...place.was, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  start_another_tapped: (place) => {
    assertShowing(place, "session_ended");
    const { speaks, was } = place;
    if (was.kind !== "hosted") {
      return { place: atStart({ speaks, problem: null }), effects: [{ kind: "leave_link" }] };
    }
    return cameOf(was) === null
      ? cancelling(speaks, was.hostKey)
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
  const { session, speaks, conversation } = place;
  const wasIn = { guestKey: session.guest_key, conversation };
  if (session.kind === "visiting") {
    return {
      place: { kind: "session_ended", speaks, was: { ...wasIn, kind: "visited" } },
      effects: [...lettingGoOf(place), forgetting(session.guest_key)],
    };
  }
  const { host_key: hostKey, costs_credits: paid } = session;
  if (!paid) {
    return {
      place: { kind: "session_ended", speaks, was: { ...wasIn, kind: "hosted", hostKey, endedHere, receipt: null } },
      effects: [...lettingGoOf(place), forgetting(hostKey)],
    };
  }
  return {
    place: {
      kind: "session_ended",
      speaks,
      was: { ...wasIn, kind: "hosted", hostKey, endedHere, receipt: "preparing" },
    },
    effects: [
      ...lettingGoOf(place),
      asking({ kind: "see_receipt", host_key: hostKey }),
      { kind: "later", seconds: RECEIPT_SLOW_AFTER_SECONDS, happening: { kind: "receipt_slow" } },
    ],
  };
}

export function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

export interface ToldShown {
  readonly stage: "preparing" | "slow" | "come";
  readonly says: string;
}

interface HostsReceiptShown {
  readonly told: ToldShown | null;
  readonly came: ReceiptShown | null;
}

interface EndedShown {
  readonly line: string;
  readonly receipt: HostsReceiptShown | null;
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
      const ending = told.endedHere && typeof told.receipt === "string";
      return { line: ending ? "Ending the session." : ENDED_LINE, receipt: receiptTold(told, time) };
    }
  }
}

function receiptTold({ endedHere, receipt }: Hosted, time: TimeShown): HostsReceiptShown | null {
  if (receipt === null) {
    return null;
  }
  if (typeof receipt === "object") {
    return {
      told: receipt.out_of_credits ? { stage: "come", says: "Your Credits ran out." } : null,
      came: receiptShown(receipt, time),
    };
  }
  switch (receipt) {
    case "preparing":
      return { told: { stage: "preparing", says: "Preparing your receipt." }, came: null };
    case "slow":
      return {
        told: {
          stage: "slow",
          says: endedHere
            ? "This is taking longer than usual. Keep this page open until the session has ended."
            : "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.",
        },
        came: null,
      };
  }
}

const cameOf = ({ receipt }: Hosted): Receipt | null => (typeof receipt === "string" ? null : receipt);

export const ENDED_LINE = "The session has ended.";

const ENDED_LINES = {
  started: ENDED_LINE,
  ended: "The Host ended the session before it started.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
