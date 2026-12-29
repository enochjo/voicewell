import type { SessionEnded } from "../wire/session_messages";
import { ASKED_AGAIN_AFTER_SECONDS, asking, askingLater, hostKeyIn } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, placeIn } from "./held";
import { forgetting } from "./kept";
import { micWanted } from "./mic";
import { atStart, endedHosting, endedVisiting, type Hosted, type PlaceOf } from "./place";
import {
  type ReceiptAt,
  type ReceiptPart,
  type ReceiptShown,
  receiptCome,
  receiptShown,
  receiptSlow,
  type TimeShown,
} from "./receipt";
import { askingToEnd, cancelling } from "./start";
import { type Effect, type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

export const endingHandlers: Handlers<EndingHappening> = {
  end_confirmed: onlyHappensAt({
    in_session: (place) => {
      if (!place.session.hosting) {
        throw new Error("The page got End session, but isn't the Host's");
      }
      const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
      return {
        to: endedHosting(place, { endedHere: true }),
        effects: [askingToEnd(hostKeyIn(place.key)), telling, ...lettingGoOf(place), ...awaitingReceipt(place)],
      };
    },
  }),
  receipt_slow: mayComeLate({
    session_ended: (place) => {
      const was = hostedIn(place);
      const receipt = was === null ? null : slowed(was.receipt);
      return { to: was === null || receipt === null ? place : { ...place, was: { ...was, receipt } }, effects: [] };
    },
  }),
  start_another_tapped: onlyHappensAt({
    session_ended: (place) => {
      const was = hostedIn(place);
      if (was === null) {
        return { to: atStart(place, null), effects: [{ kind: "leave_invite" }] };
      }
      return awaited(was.receipt) === null
        ? { to: atStart(place, null), effects: [] }
        : cancelling(place, hostKeyIn(place.key));
    },
  }),
};

export const endingAnswers: PlaceAnswers<"see_receipt"> = {
  see_receipt: mayComeLate({
    session_ended: (place, answer, { asked }) => {
      const was = hostedIn(place);
      const receipt = was === null ? null : awaited(was.receipt);
      if (was === null || receipt === null) {
        return { to: place, effects: [] };
      }
      if (answer?.kind === "receipt") {
        return {
          to: { ...place, was: { ...was, receipt: receiptCome(receipt, answer) } },
          effects: [forgetting(asked.host_key)],
        };
      }
      const after = answer === null ? ASKED_AGAIN_AFTER_SECONDS : RECEIPT_ASKED_AGAIN_AFTER_SECONDS;
      return { to: place, effects: [askingLater(asked, after)] };
    },
  }),
};

function hostedIn({ was }: PlaceOf<"session_ended">): Hosted | null {
  switch (was.kind) {
    case "hosted":
      return was;
    case "visited":
    case "unseen":
      return null;
  }
}

function slowed(receipt: ReceiptPart): ReceiptAt<"slow"> | null {
  switch (receipt.kind) {
    case "preparing":
      return receiptSlow(receipt);
    case "slow":
    case "come":
      return null;
  }
}

function awaited(receipt: ReceiptPart): ReceiptAt<"preparing" | "slow"> | null {
  switch (receipt.kind) {
    case "preparing":
    case "slow":
      return receipt;
    case "come":
      return null;
  }
}

function comeIn(receipt: ReceiptPart): ReceiptAt<"come"> | null {
  switch (receipt.kind) {
    case "come":
      return receipt;
    case "preparing":
    case "slow":
      return null;
  }
}

const RECEIPT_ASKED_AGAIN_AFTER_SECONDS = 0.5;

const RECEIPT_SLOW_AFTER_SECONDS = 10;

export const endingTold: Handlers<SessionEnded> = {
  session_ended: onlyHappensAt({
    in_session: (place) =>
      place.session.hosting
        ? {
            to: endedHosting(place, { endedHere: false }),
            effects: [...lettingGoOf(place), ...awaitingReceipt(place)],
          }
        : {
            to: endedVisiting(place),
            effects: [...lettingGoOf(place), forgetting(place.key)],
          },
  }),
};

const awaitingReceipt = ({ key }: PlaceOf<"in_session">): readonly Effect[] => [
  asking({ kind: "see_receipt", host_key: hostKeyIn(key) }),
  { kind: "later", seconds: RECEIPT_SLOW_AFTER_SECONDS, happening: { kind: "receipt_slow" } },
];

export function lettingGoOf(place: PlaceOf<"joining" | "in_session">): readonly Effect[] {
  const mic = place.kind === "in_session" && micWanted(place.recorder);
  return [{ kind: "let_go", connection: "text" }, ...(mic ? [{ kind: "let_go", connection: "audio" } as const] : [])];
}

export interface ReceiptLineShown {
  readonly stage: ReceiptPart["kind"];
  readonly says: string;
  readonly waits: boolean;
  readonly over: boolean;
}

interface EndedShown {
  readonly line: string;
  readonly said: readonly ReceiptLineShown[] | null;
  readonly come: ReceiptShown | null;
}

interface ShownWhen {
  readonly preparingRead: boolean;
  readonly time: TimeShown;
}

export function endedShown(page: PageHeld, { preparingRead, time }: ShownWhen): EndedShown {
  const { was } = placeIn(page, "session_ended");
  switch (was.kind) {
    case "unseen":
      return { line: ENDED_LINES[was.notStarted ?? "started"], said: null, come: null };
    case "visited":
      return { line: ENDED_LINE, said: null, come: null };
    case "hosted": {
      const come = preparingRead ? comeIn(was.receipt) : null;
      return {
        line: was.endedHere && come === null ? "Ending the session." : ENDED_LINE,
        said: saidOf(was, come),
        come: come === null ? null : receiptShown(come.receipt, time),
      };
    }
  }
}

const isSlow = ({ kind }: ReceiptPart): boolean => kind === "slow";

function saidOf({ endedHere, receipt }: Hosted, come: ReceiptAt<"come"> | null): readonly ReceiptLineShown[] {
  const wasSlow = isSlow(receipt) || come?.after === "slow";
  const lines = [
    { stage: "preparing", says: "Preparing your receipt.", waits: true } as const,
    ...(wasSlow ? [{ stage: "slow", says: endedHere ? SLOW_TO_END : SLOW_TO_COME, waits: true } as const] : []),
    ...(come === null
      ? []
      : [{ stage: "come", says: come.receipt.out_of_credits ? RAN_OUT : HERE, waits: false } as const]),
  ];
  return lines.map((line, at) => ({ ...line, over: at < lines.length - 1 }));
}

const SLOW_TO_END = "This is taking longer than usual. Keep this page open until the session has ended.";

const SLOW_TO_COME = "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.";

const RAN_OUT = "Your Credits ran out. Here's your receipt.";

const HERE = "Here's your receipt.";

export const ENDED_LINE = "The session has ended.";

const ENDED_LINES = {
  started: ENDED_LINE,
  ended: "The Host ended the session before it started. They can start another.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
