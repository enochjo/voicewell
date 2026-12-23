// The Scripted World: the Phone page's World in checks and on the try page. It plays a Scene, then answers the page as
// the Front desk and the session would, in the Phone link's own messages, on a clock that moves only when stepped.

import { type Answers as AnswersTo, ASKS, type AskEffect } from "../../page/src/pure_piece/front_desk";
import type { Effect } from "../../page/src/pure_piece/step";
import type { Happening } from "../../page/src/pure_piece/whole_page";
import {
  type AllRoomsBusy,
  type BecameAMember,
  type CheckoutOpened,
  type Groups,
  type GuestsPhone,
  groupNameHeader,
  type HostsPhone,
  type ReceiptKept,
  type ReceiptNotYet,
  type RefundOrDeleteAnswer,
  type SignedIn,
  type SignedOut,
  type StartEnded,
  type Starting,
  type StartProgress,
  type ToPhone,
} from "../../page/src/world/phone_link";
import type { MakeWorld, World } from "../../page/src/world/world";
import type { SteppedClock } from "./stepped_clock";

/** How the Front desk and the session answer in a Scene, in the Phone link's messages; null where one never answers. */
export interface Answers {
  /** Whether the Front desk can be reached. Where it can't, the page finds that out at once. */
  readonly reached: boolean;
  /** Whether the page is signed in, until it signs in or out. */
  readonly account: SignedIn | SignedOut | null;
  readonly signedIn: SignedIn;
  readonly signedOut: SignedOut;
  readonly groups: Groups;
  readonly sessionStart: Starting | AllRoomsBusy | null;
  /** Each answer to how a start goes, in turn, then the last again. */
  readonly progress: readonly [StartProgress, ...StartProgress[]];
  readonly startEnded: StartEnded;
  /** Each answer to asking for the ended session's Receipt, in turn, then the last again. */
  readonly receipt: readonly [ReceiptKept | ReceiptNotYet, ...(ReceiptKept | ReceiptNotYet)[]];
  readonly refund: RefundOrDeleteAnswer;
  readonly deletion: RefundOrDeleteAnswer;
  readonly membership: BecameAMember;
  readonly session: Session;
}

/** What the session tells a Phone. */
export interface Session {
  /** Told as the Phone's text connection opens. */
  readonly joined: HostsPhone | GuestsPhone;
  /** Told once its mic is on, and again once it is let back in. */
  readonly said: readonly ToPhone[];
  /** Told a few seconds after its mic is on. */
  readonly saidLater: readonly ToPhone[];
  /** Whether the first ask for the mic fails; the next opens it. */
  readonly refusesMic: boolean;
}

/** Which Scene: the Screen it opens, by name, with the figures a session usually has or the longest one may. */
export interface SceneNamed {
  readonly name: string;
  readonly figures: "usual" | "longest";
}

/** A Screen's starting state. */
export interface Scene extends SceneNamed {
  /** What the page is opened at: a path on its own origin. */
  readonly address: string;
  /** The languages the phone is in, or null for the device's own. */
  readonly languages: readonly string[] | null;
  readonly answers: Answers;
  /** What happens to the page before it is first drawn, in order. */
  readonly happenings: readonly Happening[];
}

// The rate the mic records at, in samples a second: an iPhone's.
const MIC_RATE = 48_000;
// How long after its mic comes on, in seconds, a Phone is told what is said later: past any motion a tap sets off.
const LATER = 4;
// The Front desk's answer to buying, which every Scene shares.
const CHECKOUT: CheckoutOpened = { kind: "checkout_opened", address: "https://checkout.stripe.test/the-checkout" };

/** The World that plays `scene` on `clock`. The page is first drawn once the Scene has played. */
export function scriptedWorld({ address, languages, answers, happenings }: Scene, clock: SteppedClock): MakeWorld {
  return (happened): World => {
    const due: (() => void)[] = [];
    const unplayed = [...happenings];
    // Stops the session telling what it says later.
    let nothingLater = () => {};
    // Whether the session has told what was said.
    let hasSaid = false;
    // Whether the Phone has said its language since it was let in.
    let languageSaid = false;
    let { refusesMic } = answers.session;
    let playing = false;
    // Draws the page, until it has.
    let drawnFirst: (() => void) | null = null;

    // Tells every answer due, then the next happening, until neither is left; the page asks again as it takes each.
    const play = () => {
      playing = true;
      for (let next = due.shift(); next !== undefined; next = due.shift()) {
        next();
        if (due.length === 0) {
          const happening = unplayed.shift();
          if (happening !== undefined) {
            due.push(() => happened(happening));
          }
        }
      }
      playing = false;
      drawnFirst?.();
      drawnFirst = null;
    };
    const answer = (then: () => void) => {
      due.push(then);
      if (!playing) {
        queueMicrotask(play);
      }
    };
    // The session telling the page `message` on its text connection.
    const sessionTells = (message: ToPhone) =>
      answer(() => happened({ kind: "message_arrived", text: JSON.stringify(message) }));
    // What is due at once comes as the Scene plays; what is due later, once the clock is stepped that far.
    const answerAfter = (seconds: number, then: () => void) => {
      if (seconds === 0) {
        answer(then);
      } else {
        clock.after(seconds, () => answer(then));
      }
    };
    let { account } = answers;
    // The Front desk's `answer` to a refund or deletion, which the page is signed in as from then on, unless refused.
    const refundedOrDeleted = (answer: RefundOrDeleteAnswer) => {
      account = answer.kind === "end_session_first" ? account : answer;
      return answer;
    };
    // Each of `inTurn`, one an ask, then the last again.
    const following = <Answer>(inTurn: readonly Answer[]) => {
      const left = [...inTurn];
      return () => (left.length > 1 ? left.shift() : left[0]) ?? null;
    };
    // What the Front desk answers each ask, null where it never does.
    const frontDesk: {
      readonly [Name in keyof AnswersTo]: (headers: AskEffect<Name>["headers"]) => AnswersTo[Name] | null;
    } = {
      account: () => account,
      sign_in: () => {
        account = answers.signedIn;
        return account;
      },
      sign_out: () => {
        account = answers.signedOut;
        return account;
      },
      groups: () => answers.groups,
      make_group: (headers) => ({
        kind: "group_made",
        group: "the-new-group",
        name: decodeURIComponent(headers[groupNameHeader] ?? ""),
      }),
      buy: () => CHECKOUT,
      refund: () => refundedOrDeleted(answers.refund),
      delete_account: () => refundedOrDeleted(answers.deletion),
      start_session: () => answers.sessionStart,
      start_progress: following(answers.progress),
      end_start: () => answers.startEnded,
      session_receipt: following(answers.receipt),
      become_a_member: () => answers.membership,
    };

    function carryOut(effect: Effect): void {
      switch (effect.kind) {
        case "ask_front_desk": {
          const { ask, headers, after } = effect;
          const answered = (text: string | null) =>
            happened({ kind: "front_desk_answered", ask, headers, text, at: clock.now() });
          answerAfter(after, () => {
            const given = answers.reached ? frontDesk[ask](headers) : null;
            if (given !== null || !answers.reached) {
              answered(given && JSON.stringify(given));
            } else {
              answerAfter(ASKS[ask].within, () => answered(null));
            }
          });
          return;
        }
        // The wait to say so is over already in a Scene where the Front desk can't be reached.
        case "later": {
          const { happening } = effect;
          const waits = happening.kind === "still_unanswered" || happening.kind === "sign_in_unanswered";
          const silent = !answers.reached && waits;
          answerAfter(silent ? 0 : effect.seconds, () => happened(happening));
          return;
        }
        case "connect":
          languageSaid = false;
          sessionTells(answers.session.joined);
          return;
        // The mic hears nothing, so the session only tells what was said, on the text connection.
        case "record":
          if (refusesMic) {
            refusesMic = false;
            answer(() => happened({ kind: "recorder_failed" }));
          } else {
            answer(() => happened({ kind: "recorder_started", rate: MIC_RATE, at: clock.now() }));
          }
          if (!hasSaid) {
            answers.session.said.forEach(sessionTells);
            nothingLater = clock.after(LATER, () => answers.session.saidLater.forEach(sessionTells));
          }
          hasSaid = true;
          return;
        // The session tells every Phone a Voice's new name; the audio connection hears nothing.
        case "tell_session":
          if (effect.connection === "text" && effect.message.kind === "name_voice") {
            sessionTells({ kind: "voice_named", voice: effect.message.voice, name: effect.message.name });
          } else if (effect.connection === "text" && effect.message.kind === "reading_language_chosen") {
            if (hasSaid && !languageSaid) {
              answers.session.said.forEach(sessionTells);
            }
            languageSaid = true;
          }
          return;
        case "copy":
          answer(() => happened({ kind: "link_copied" }));
          return;
        case "let_go":
          if (effect.connection === "text") {
            nothingLater();
          }
          return;
        // Each Scene opens afresh, so nothing is kept.
        case "keep_sign_in":
        case "keep_start":
        case "keep_mark":
        // The session hears no sound and is told nothing back.
        case "send_audio":
        // Stripe's Checkout page and the share sheet open outside the page, and tell it nothing.
        case "open_checkout":
        case "close_checkout":
        case "share":
          return;
      }
    }

    return {
      opening: {
        address: new URL(address, window.location.href).href,
        languages: languages ?? navigator.languages,
        keptMark: null,
        keptStart: null,
        keptSignIn: null,
      },
      carryOut,
      opened: (draw) => {
        drawnFirst = draw;
        queueMicrotask(play);
      },
      newMark: () => "the-start-mark",
      clock,
      // Google's own button needs Google's servers, so a plain one stands in, signing in at a tap.
      showGoogleButton: (parent) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Continue with Google";
        button.addEventListener("click", () => happened({ kind: "google_signed_in", idToken: "the-id-token" }));
        parent.replaceChildren(button);
        return () => button.remove();
      },
    };
  };
}
