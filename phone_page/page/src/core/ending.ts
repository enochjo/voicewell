import type { HostKey, Receipt } from "../wire/front_desk_asks";
import type { SessionEnded } from "../wire/session_messages";
import { askingAgain } from "./effect";
import { ASKED_AGAIN_AFTER_SECONDS, hostsKey } from "./front_desk";
import type { EndingHappening } from "./happening";
import { type PageHeld, placeIn } from "./held";
import { forgetting } from "./kept";
import { lastSettled } from "./last_session";
import { changes, type StepTo, stays } from "./machine";
import { ENDED_LINE, hostedIn, receiptMoved, type SessionWas } from "./over";
import { atStart, endedByHost, endedHosting, endedVisiting, type Place } from "./place";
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
import { type AtPlaces, type Handlers, mayComeLate, mayComeLateFor, onlyHappensAt, type PlaceAnswers } from "./step";

const receiptNow = (moves: (was: ReceiptPart) => StepTo<ReceiptPart>): AtPlaces<readonly []> => ({
  session_ended: (place) => changes(place, { was: receiptIn(place.was, moves) }, []),
});

function receiptIn(was: SessionWas, moves: (was: ReceiptPart) => StepTo<ReceiptPart>): StepTo<SessionWas> {
  const hosted = hostedIn(was);
  return hosted === null ? stays(was, []) : receiptMoved(hosted, moves);
}

export const endingHandlers: Handlers<EndingHappening> = {
  end_confirmed: onlyHappensAt({
    in_session: (place) => {
      const { hosting } = place.ready.session;
      if (!hosting) {
        throw new Error("The page got End session, but isn't the Host's");
      }
      const key = hostsKey({ key: place.key, hosting });
      const telling = { kind: "tell_session", connection: "text", message: { kind: "end_session" } } as const;
      return endedByHost(place, key, [askingToEnd(key), telling]);
    },
  }),
  preparing_read: mayComeLate(receiptNow(receiptOncePreparingRead)),
  receipt_slow: mayComeLate(receiptNow(receiptOnceSlow)),
  start_another_tapped: onlyHappensAt({
    session_ended: (place) => {
      const was = hostedIn(place.was);
      if (was === null) {
        return atStart(place, lastSettled, [{ kind: "leave_invite" }]);
      }
      return awaited(was.receipt) === null ? atStart(place, lastSettled, []) : cancelling(place, was.key);
    },
  }),
};

export const endingAnswers: PlaceAnswers<"see_receipt"> = {
  see_receipt: mayComeLateFor((place, _, { asked }) => receiptKeyAt(place) === asked.host_key, {
    session_ended: (place, answer, to) => {
      const was = hostedIn(place.was);
      const receipt = was === null ? null : awaited(was.receipt);
      if (was === null || receipt === null) {
        return stays(place, []);
      }
      if (answer?.kind === "receipt") {
        return changes(place, { was: receiptMoved(was, () => receiptCome(receipt, answer)) }, [
          forgetting(to.asked.host_key),
        ]);
      }
      const after = answer === null ? ASKED_AGAIN_AFTER_SECONDS : RECEIPT_ASKED_AGAIN_AFTER_SECONDS;
      return stays(place, [askingAgain(to, after)]);
    },
  }),
};

function receiptKeyAt(place: Place): HostKey | null {
  switch (place.kind) {
    case "session_ended":
      return hostedIn(place.was)?.key ?? null;
    case "start":
    case "starting_up":
    case "joining":
    case "in_session":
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
    case "come_late":
      return null;
  }
}

const RECEIPT_ASKED_AGAIN_AFTER_SECONDS = 0.5;

export const endingTold: Handlers<SessionEnded> = {
  session_ended: onlyHappensAt({
    in_session: (place) =>
      place.ready.session.hosting
        ? endedHosting(place, hostsKey({ key: place.key, hosting: true }))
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
    case "visited":
      return { kind: "guests", line: ENDED_LINE };
    case "ended_unseen":
      return { kind: "guests", line: "The Host ended the session before it started. They can start another." };
    case "failed_unseen":
      return { kind: "guests", line: "The session couldn't start. The Host can try again." };
    case "hosted":
      return hostedShown(was.receipt, { line: ENDED_LINE, ifSlow: SLOW_TO_COME }, time);
    case "ended_here":
      return hostedShown(was.receipt, { line: "Ending the session.", ifSlow: SLOW_TO_END }, time);
  }
}

interface WhileWaiting {
  readonly line: string;
  readonly ifSlow: string;
}

function hostedShown(receipt: ReceiptPart, { line, ifSlow }: WhileWaiting, time: TimeShown): EndedShown {
  const waiting = { kind: "hosts", line, come: null } as const;
  const preparing = { kind: "waits", stage: "preparing", says: "Preparing your receipt." } as const;
  const slow = { kind: "waits", stage: "slow", says: ifSlow } as const;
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
    case "come":
      return comeShown(receipt.receipt, [preparing], time);
    case "come_late":
      return comeShown(receipt.receipt, [preparing, slow], time);
  }
}

type Waited = Omit<Extract<ReceiptLineShown, { readonly kind: "waits" }>, "over">;

const comeShown = (receipt: Receipt, waited: readonly Waited[], time: TimeShown): EndedShown => ({
  kind: "hosts",
  line: ENDED_LINE,
  said: [
    ...waited.map((each) => ({ ...each, over: true })),
    { kind: "here", says: receipt.out_of_credits ? RAN_OUT : HERE },
  ],
  come: receiptShown(receipt, time),
});

const SLOW_TO_END = "This is taking longer than usual. Keep this page open until the session has ended.";

const SLOW_TO_COME = "Your receipt is taking longer than usual. Once it's ready, it's in your Account too.";

const HERE = "Here's your receipt.";

const RAN_OUT = `Your Credits ran out. ${HERE}`;
