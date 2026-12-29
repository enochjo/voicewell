import type { SessionEnded } from "../wire/session_messages";
import { ASKED_AGAIN_AFTER_SECONDS, askingLater, hostsKey } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, placeIn } from "./held";
import { forgetting } from "./kept";
import { changes, type StepTo, stays } from "./machine";
import type { SessionWasAt } from "./over";
import { atStart, endedHosting, endedVisiting, type PlaceOf } from "./place";
import {
  type ReceiptAt,
  type ReceiptPart,
  type ReceiptShown,
  receiptCome,
  receiptOncePreparingRead,
  receiptOnceSlow,
  receiptShown,
  type TimeShown,
} from "./receipt";
import { askingToEnd, cancelling } from "./start";
import { type AtPlaces, type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

const receiptNow = (moves: (was: ReceiptPart) => StepTo<ReceiptPart>): AtPlaces<readonly []> => ({
  session_ended: (place) => {
    const was = hostedIn(place);
    return was === null
      ? stays(place, [])
      : changes(place, { was: changes(was, { receipt: moves(was.receipt) }, []) }, []);
  },
});

export const endingHandlers: Handlers<EndingHappening> = {
  end_confirmed: onlyHappensAt({
    in_session: (place) => {
      if (!place.session.hosting) {
        throw new Error("The page got End session, but isn't the Host's");
      }
      const key = hostsKey({ key: place.key, hosting: place.session.hosting });
      const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
      return endedHosting(place, { key, endedHere: true }, [askingToEnd(key), telling]);
    },
  }),
  preparing_read: mayComeLate(receiptNow(receiptOncePreparingRead)),
  receipt_slow: mayComeLate(receiptNow(receiptOnceSlow)),
  start_another_tapped: onlyHappensAt({
    session_ended: (place) => {
      const was = hostedIn(place);
      if (was === null) {
        return atStart(place, { problem: null, cancelling: null }, [{ kind: "leave_invite" }]);
      }
      return awaited(was.receipt) === null
        ? atStart(place, { problem: null, cancelling: null }, [])
        : cancelling(place, was.key);
    },
  }),
};

export const endingAnswers: PlaceAnswers<"see_receipt"> = {
  see_receipt: mayComeLate({
    session_ended: (place, answer, { asked }) => {
      const was = hostedIn(place);
      const receipt = was === null ? null : awaited(was.receipt);
      if (was === null || receipt === null) {
        return stays(place, []);
      }
      if (answer?.kind === "receipt") {
        const come = changes(was, { receipt: receiptCome(receipt, answer) }, []);
        return changes(place, { was: come }, [forgetting(asked.host_key)]);
      }
      const after = answer === null ? ASKED_AGAIN_AFTER_SECONDS : RECEIPT_ASKED_AGAIN_AFTER_SECONDS;
      return stays(place, [askingLater(asked, after)]);
    },
  }),
};

function hostedIn({ was }: PlaceOf<"session_ended">): SessionWasAt<"hosted"> | null {
  switch (was.kind) {
    case "hosted":
      return was;
    case "visited":
    case "unseen":
      return null;
  }
}

function awaited(receipt: ReceiptPart): ReceiptAt<"preparing" | "awaited" | "slow"> | null {
  switch (receipt.kind) {
    case "preparing":
    case "awaited":
    case "slow":
      return receipt;
    case "come_early":
    case "come":
      return null;
  }
}

const RECEIPT_ASKED_AGAIN_AFTER_SECONDS = 0.5;

export const endingTold: Handlers<SessionEnded> = {
  session_ended: onlyHappensAt({
    in_session: (place) =>
      place.session.hosting
        ? endedHosting(place, { key: hostsKey({ key: place.key, hosting: true }), endedHere: false }, [])
        : endedVisiting(place, [forgetting(place.key)]),
  }),
};

export type ReceiptLineShown =
  | {
      readonly kind: "waits";
      readonly stage: "preparing" | "slow";
      readonly says: string;
      readonly over: boolean;
    }
  | { readonly kind: "here"; readonly says: string };

type EndedShown =
  | { readonly kind: "guests"; readonly line: string }
  | {
      readonly kind: "hosts";
      readonly line: string;
      readonly said: readonly ReceiptLineShown[];
      readonly come: ReceiptShown | null;
    };

export const lineOverShown = (line: ReceiptLineShown): boolean => line.kind === "waits" && line.over;

export function endedShown(page: PageHeld, time: TimeShown): EndedShown {
  const { was } = placeIn(page, "session_ended");
  switch (was.kind) {
    case "unseen":
      return { kind: "guests", line: ENDED_LINES[was.notStarted ?? "started"] };
    case "visited":
      return { kind: "guests", line: ENDED_LINE };
    case "hosted":
      return hostedShown(was, time);
  }
}

function hostedShown({ endedHere, receipt }: SessionWasAt<"hosted">, time: TimeShown): EndedShown {
  const waiting = { kind: "hosts", line: endedHere ? "Ending the session." : ENDED_LINE, come: null } as const;
  const preparing = { kind: "waits", stage: "preparing", says: "Preparing your receipt." } as const;
  const slow = { kind: "waits", stage: "slow", says: endedHere ? SLOW_TO_END : SLOW_TO_COME } as const;
  switch (receipt.kind) {
    case "preparing":
    case "come_early":
    case "awaited":
      return { ...waiting, said: [{ ...preparing, over: false }] };
    case "slow":
      return {
        ...waiting,
        said: [
          { ...preparing, over: true },
          { ...slow, over: false },
        ],
      };
    case "come": {
      const waited = wasSlow(receipt) ? [preparing, slow] : [preparing];
      return {
        kind: "hosts",
        line: ENDED_LINE,
        said: [
          ...waited.map((line) => ({ ...line, over: true })),
          { kind: "here", says: receipt.receipt.out_of_credits ? RAN_OUT : HERE },
        ],
        come: receiptShown(receipt.receipt, time),
      };
    }
  }
}

function wasSlow({ after }: ReceiptAt<"come">): boolean {
  switch (after) {
    case "slow":
      return true;
    case "come_early":
    case "awaited":
      return false;
  }
}

const SLOW_TO_END = "This is taking longer than usual. Keep this page open until the session has ended.";

const SLOW_TO_COME = "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.";

const HERE = "Here's your receipt.";

const RAN_OUT = `Your Credits ran out. ${HERE}`;

export const ENDED_LINE = "The session has ended.";

const ENDED_LINES = {
  started: ENDED_LINE,
  ended: "The Host ended the session before it started. They can start another.",
  failed: "The session couldn't start. The Host can try again.",
} as const;
