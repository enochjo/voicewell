import type { Receipt } from "../wire/front_desk_asks";
import type { AnswerHandlers } from "./answers_wanted";
import { asking, askingLater, askingToEnd } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { forgetting } from "./kept";
import { micWanted } from "./mic";
import type { Hosted, Place, PlaceOf } from "./place";
import { hostKeyOf } from "./place";
import { type ReceiptShown, receiptShown, type TimeShown } from "./receipt";
import { atStart, cancelling, ENDED_LINE } from "./start";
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
  receipt_slow: (place, { begunFor }) =>
    place.kind === "session_ended" &&
    place.was.kind === "hosted" &&
    place.was.hostKey === begunFor &&
    place.was.receipt === "preparing"
      ? { place: { ...place, was: { ...place.was, receipt: "slow" } }, effects: [] }
      : unchanged(place),
  done_tapped: (place) => {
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
      throw new Error(`The page got a Receipt for the session its Host ended while showing ${place.kind}`);
    }
    if (answer.kind === "no_receipt_yet") {
      return { place, effects: [askingLater(asked, RECEIPT_ASKED_AGAIN_AFTER_SECONDS)] };
    }
    return {
      place: { ...place, was: { ...place.was, receipt: answer } },
      effects: [forgetting(asked.host_key)],
    };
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
      { kind: "later", seconds: RECEIPT_SLOW_AFTER_SECONDS, happening: { kind: "receipt_slow", begunFor: hostKey } },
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

type HostsReceiptShown =
  | (ToldShown & { readonly stage: "preparing" | "slow" })
  | { readonly stage: "come"; readonly says: string | null; readonly came: ReceiptShown };

interface EndingTold {
  readonly line: string;
  readonly receipt: HostsReceiptShown | null;
}

export interface EndedShown {
  readonly told: EndingTold;
  readonly untilRead: EndingTold;
}

export function endedShown(page: PageHeld, time: TimeShown): EndedShown | null {
  const { place } = pageIn(page);
  if (place.kind !== "session_ended") {
    return null;
  }
  const { was } = place;
  const isCome = was.kind === "hosted" && cameOf(was) !== null;
  const told = endingTold(was, time);
  return { told, untilRead: isCome ? endingTold({ ...was, receipt: "preparing" }, time) : told };
}

function endingTold(was: PlaceOf<"session_ended">["was"], time: TimeShown): EndingTold {
  switch (was.kind) {
    case "unseen":
      return { line: ENDED_LINES[was.notStarted ?? "started"], receipt: null };
    case "visited":
      return { line: ENDED_LINE, receipt: null };
    case "hosted": {
      const ending = was.endedHere && typeof was.receipt === "string";
      return { line: ending ? "Ending session" : ENDED_LINE, receipt: receiptTold(was, time) };
    }
  }
}

function receiptTold({ endedHere, receipt }: Hosted, time: TimeShown): HostsReceiptShown | null {
  if (receipt === null) {
    return null;
  }
  if (typeof receipt === "object") {
    return {
      stage: "come",
      says: receipt.out_of_credits ? "Your Credits ran out." : null,
      came: receiptShown(receipt, time),
    };
  }
  switch (receipt) {
    case "preparing":
      return { stage: "preparing", says: "Preparing your receipt." };
    case "slow":
      return {
        stage: "slow",
        says: endedHere ? "Keep this page open until the session has ended." : "Your receipt will be in your Account.",
      };
  }
}

const cameOf = ({ receipt }: Hosted): Receipt | null => (typeof receipt === "string" ? null : receipt);

const ENDED_LINES = {
  started: ENDED_LINE,
  ended: "The Host ended the session before it started.",
  failed: "The session couldn't start.",
} as const;
