// The Scripted World: the Phone page's World in checks and on the try page. It plays a Scene, then answers the page as
// the Front desk and the session would, in the Phone link's own messages, on a clock that moves only when stepped.
import {
  type AccountDeleted,
  type AllRoomsBusy,
  type BecameAMember,
  type CheckoutOpened,
  type GroupMade,
  type Groups,
  type GuestsPhone,
  groupNameHeader,
  type HostsPhone,
  type ReceiptKept,
  type ReceiptNotYet,
  type Refunded,
  type SignedIn,
  type SignedOut,
  type StartEnded,
  type Starting,
  type StartProgress,
  type ToPhone,
} from "../../page/src/phone_link";
import type { Effect, Happening, MenuPlace, SignInEffect } from "../../page/src/pure_piece";
import type { MakeWorld, Showing, World } from "../../page/src/world";
import type { SteppedClock } from "./stepped_clock";

/**
 * How the Front desk and the session answer in a Scene, each ask with one message, as the Phone link types it; null
 * where it is yet to answer. Whether the page is signed in is `account` until it signs in or out.
 */
export interface Answers {
  readonly account: SignedIn | SignedOut;
  readonly signedIn: SignedIn;
  readonly signedOut: SignedOut;
  readonly groups: Groups;
  readonly sessionStart: Starting | AllRoomsBusy | null;
  /** Each answer to how a start goes, in turn, then the last again. */
  readonly progress: readonly [StartProgress, ...StartProgress[]];
  readonly receipt: ReceiptKept | ReceiptNotYet;
  readonly membership: BecameAMember;
  readonly session: Session;
}

/**
 * What the session tells a Phone: `joined` as its text connection opens, or nothing, yet, then each of `said` once its
 * mic is on. A session that is `lost` then stops letting the Phone in.
 */
export interface Session {
  readonly joined: HostsPhone | GuestsPhone | null;
  readonly said: readonly ToPhone[];
  readonly lost: boolean;
}

/**
 * A named starting point: the page opened afresh at `address`, a path on the page's own origin, its menu's button
 * where `menuPlace` keeps it, then each of `happenings` in order, the World answering as `answers` say.
 */
export interface Scene {
  readonly name: string;
  readonly address: string;
  readonly menuPlace: MenuPlace | null;
  readonly answers: Answers;
  readonly happenings: readonly Happening[];
}

// The rate the mic records at, in samples a second: an iPhone's.
const MIC_RATE = 48_000;
// The Front desk's answers that every Scene shares: ending a start, buying, refunding and deleting an Account.
const START_ENDED: StartEnded = { kind: "start_ended" };
const CHECKOUT: CheckoutOpened = { kind: "checkout_opened", address: "https://checkout.stripe.test/the-checkout" };
const REFUNDED: Refunded = { kind: "refunded", text: "$4.93 is refunded to your card." };
const DELETED: AccountDeleted = { kind: "account_deleted" };

/**
 * The World that plays `scene` on `clock`, telling `shown` what the page shows; the page opens afresh in it, at the
 * Scene's address on this origin.
 */
export function scriptedWorld(
  { address, menuPlace, answers, happenings }: Scene,
  clock: SteppedClock,
  shown: (showing: Showing) => void,
): MakeWorld {
  return ({ happened, signInHappened }): World => {
    const due: (() => void)[] = [];
    const unplayed = [...happenings];
    // What the session has yet to tell, told once, as the mic first comes on.
    let unsaid = answers.session.said;
    // How the start goes the next time the page asks.
    const progress = [...answers.progress];
    let playing = false;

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
    };
    const answer = (then: () => void) => {
      due.push(then);
      if (!playing) {
        queueMicrotask(play);
      }
    };
    // The session telling the page `message` on its text connection.
    const told = (message: ToPhone) =>
      answer(() => happened({ kind: "message_arrived", text: JSON.stringify(message) }));
    // What is due at once comes as the Scene plays; what is due later, once the clock is stepped that far.
    const answerAfter = (seconds: number, then: () => void) => {
      if (seconds === 0) {
        answer(then);
      } else {
        clock.after(seconds, () => answer(then));
      }
    };

    // How the Front desk answers whether the page is signed in: as the Scene says until it signs in or out.
    let account: SignedIn | SignedOut = answers.account;

    function carryOut(effect: Effect | SignInEffect): void {
      switch (effect.kind) {
        case "ask_front_desk":
          if (effect.ask === "sign_in") {
            account = answers.signedIn;
          } else if (effect.ask === "sign_out") {
            account = answers.signedOut;
          }
          answerAfter(effect.after, () => signInHappened({ kind: "sign_in_answered", text: JSON.stringify(account) }));
          return;
        case "ask_groups":
          if (effect.ask === "groups") {
            answer(() => signInHappened({ kind: "groups_answered", text: JSON.stringify(answers.groups) }));
          } else {
            const made: GroupMade = {
              kind: "group_made",
              group: "the-new-group",
              name: decodeURIComponent(effect.headers[groupNameHeader] ?? ""),
            };
            answer(() => signInHappened({ kind: "group_made_answered", text: JSON.stringify(made) }));
          }
          return;
        case "start_session": {
          const { sessionStart } = answers;
          if (sessionStart !== null) {
            answer(() => happened({ kind: "front_desk_answered", text: JSON.stringify(sessionStart) }));
          }
          return;
        }
        case "ask_progress":
          answerAfter(effect.after, () => {
            const going = progress.length > 1 ? progress.shift() : progress[0];
            happened({ kind: "progress_answered", text: JSON.stringify(going), at: clock.now() });
          });
          return;
        case "connect": {
          const { joined } = answers.session;
          if (joined !== null) {
            answer(() => happened({ kind: "message_arrived", text: JSON.stringify(joined) }));
          }
          return;
        }
        // The mic hears nothing, so the session only tells what was said, on the text connection.
        case "record":
          answer(() => happened({ kind: "recorder_started", rate: MIC_RATE, at: clock.now() }));
          for (const message of unsaid) {
            told(message);
          }
          unsaid = [];
          if (answers.session.lost) {
            answer(() => happened({ kind: "connection_closed", connection: "text", closed: "NOT_LET_IN" }));
          }
          return;
        // The session tells every Phone a Voice's new name, and that it ended; the audio connection hears nothing.
        case "tell_session":
          if (effect.connection === "text" && effect.message.kind === "name_voice") {
            told({ kind: "voice_named", voice: effect.message.voice, name: effect.message.name });
          } else if (effect.connection === "text" && effect.message.kind === "end_session") {
            told({ kind: "session_ended" });
          }
          return;
        case "end_start":
          answerAfter(effect.after, () =>
            happened({ kind: "start_end_answered", text: JSON.stringify(START_ENDED), headers: effect.headers }),
          );
          return;
        case "ask_receipt":
          answerAfter(effect.after, () =>
            happened({
              kind: "receipt_answered",
              text: JSON.stringify(answers.receipt),
              headers: effect.headers,
            }),
          );
          return;
        case "ask_membership":
          answer(() => happened({ kind: "membership_answered", text: JSON.stringify(answers.membership) }));
          return;
        case "ask_buy":
          answer(() => signInHappened({ kind: "buy_answered", text: JSON.stringify(CHECKOUT) }));
          return;
        case "ask_refund":
          answer(() => signInHappened({ kind: "refund_answered", text: JSON.stringify(REFUNDED) }));
          return;
        case "ask_delete_account":
          account = answers.signedOut;
          answer(() => signInHappened({ kind: "delete_account_answered", text: JSON.stringify(DELETED) }));
          return;
        case "copy":
          answer(() => happened({ kind: "link_copied" }));
          return;
        case "copied_for":
          answerAfter(effect.seconds, () => happened({ kind: "copied_over" }));
          return;
        case "just_corrected_for":
          answerAfter(effect.seconds, () => happened({ kind: "just_corrected_over", correction: effect.correction }));
          return;
        // Each Scene opens afresh, so nothing is kept, and nothing is held to let go of.
        case "keep_sign_in":
        case "keep_start":
        case "keep_mark":
        case "let_go":
        // The session hears no sound and is told nothing back.
        case "keep_recording":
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
        languages: navigator.languages,
        keptMark: null,
        keptStart: null,
        keptSignIn: null,
        menuPlace,
      },
      carryOut,
      keepMenuPlace: () => undefined,
      shows: shown,
      clock,
      // Google's own button needs Google's servers, so a plain one stands in, signing in at a tap.
      showGoogleButton: (parent) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "quiet-button";
        button.textContent = "Continue with Google";
        button.addEventListener("click", () => signInHappened({ kind: "google_signed_in", idToken: "the-id-token" }));
        parent.replaceChildren(button);
        return () => button.remove();
      },
    };
  };
}
