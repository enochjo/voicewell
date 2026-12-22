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
import type { Ask, Effect, Happening, MenuPlace, PopUpOpen, SignInEffect } from "../../page/src/pure_piece";
import type { MakeWorld, Showing, World } from "../../page/src/world";
import type { SteppedClock } from "./stepped_clock";

/**
 * How the Front desk and the session answer in a Scene, each ask with one message, as the Phone link types it; null
 * where it never answers. Whether the page is signed in is `account` until it signs in or out.
 */
export interface Answers {
  /** Whether the Front desk can be reached; where it can't, the page finds so at once. */
  readonly reached: boolean;
  readonly account: SignedIn | SignedOut | null;
  readonly signedIn: SignedIn;
  readonly signedOut: SignedOut;
  readonly groups: Groups;
  readonly sessionStart: Starting | AllRoomsBusy | null;
  /** Each answer to how a start goes, in turn, then the last again. */
  readonly progress: readonly [StartProgress, ...StartProgress[]] | null;
  readonly receipt: ReceiptKept | ReceiptNotYet;
  readonly membership: BecameAMember;
  readonly session: Session;
}

/**
 * What the session tells a Phone: `joined` as its text connection opens, or nothing, yet; each of `said` once its mic is
 * on, and again once let back in; and each of `saidLater` a few seconds after. A session `lost` at once then stops
 * letting the Phone in; lost later, it drops the Phone, then won't let it back in. If it `refusesMicBack`, the mic of a
 * Phone let back in opens only once the page has asked twice.
 */
export interface Session {
  readonly joined: HostsPhone | GuestsPhone | null;
  readonly said: readonly ToPhone[];
  readonly saidLater: readonly ToPhone[];
  readonly lost: "at_once" | "later" | null;
  readonly refusesMicBack: boolean;
}

/**
 * A Screen's name and starting state: the page as it stands opened at `address`, a path on its own origin, its menu's
 * button where `menuPlace` keeps it, once each of `happenings` has come in order, the World answering as `answers` say,
 * with `popUp` open.
 */
export interface Scene {
  readonly name: string;
  readonly address: string;
  readonly menuPlace: MenuPlace | null;
  readonly answers: Answers;
  readonly happenings: readonly Happening[];
  readonly popUp: PopUpOpen;
}

// The rate the mic records at, in samples a second: an iPhone's.
const MIC_RATE = 48_000;
// How long after its mic comes on, in seconds, a Phone is told what is said later: past any motion a tap sets off.
const LATER = 4;
// The Front desk's answers that every Scene shares: ending a start, buying, refunding and deleting an Account.
const START_ENDED: StartEnded = { kind: "start_ended" };
const CHECKOUT: CheckoutOpened = { kind: "checkout_opened", address: "https://checkout.stripe.test/the-checkout" };
const REFUNDED: Refunded = {
  kind: "refunded",
  text: "$4.93 is on its way back to the card you paid with. Gifts are never refunded.",
};
// The Credits left once they are, the Gifts.
const CREDITS_AFTER_REFUND = "$5.00";
const DELETED: AccountDeleted = { kind: "account_deleted" };

/**
 * The World that plays `scene` on `clock`, telling `shown` what the page shows; the page is first drawn once
 * the Scene has played, at its address on this origin.
 */
export function scriptedWorld(
  { address, menuPlace, answers, happenings, popUp }: Scene,
  clock: SteppedClock,
  shown: (showing: Showing) => void,
): MakeWorld {
  return ({ happened, signInHappened }): World => {
    const due: (() => void)[] = [];
    const unplayed = [...happenings];
    // What the session has yet to tell, told once, as the mic first comes on.
    let unsaid = answers.session.said;
    let nothingLater = () => {};
    // Whether the session has told what was said; and whether the Phone has said its language since it was let in.
    let hasSaid = false;
    let spoken = false;
    let refusesMic = answers.session.refusesMicBack;
    // How the start goes the next time the page asks.
    const progress = [...(answers.progress ?? [])];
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
    // The Front desk answering an ask with what `answer` gives as it does; or, never answering, or out of reach, the
    // page finding it `unreached`.
    const frontDesk = (
      { after, within, headers }: Ask,
      answer: () => object | null | undefined,
      answered: (answer: { readonly text: string; readonly headers: Ask["headers"] }) => void,
      unreached: (unanswered: { readonly headers: Ask["headers"] }) => void,
    ) => {
      if (!answers.reached) {
        answerAfter(after, () => unreached({ headers }));
        return;
      }
      answerAfter(after, () => {
        const given = answer() ?? null;
        if (given !== null) {
          answered({ text: JSON.stringify(given), headers });
        } else {
          answerAfter(within, () => unreached({ headers }));
        }
      });
    };

    // How the Front desk answers whether the page is signed in: as the Scene says until it signs in or out, or refunds.
    let account = answers.account;

    function carryOut(effect: Effect | SignInEffect): void {
      switch (effect.kind) {
        case "ask_front_desk":
          if (effect.ask === "sign_in") {
            account = answers.signedIn;
          }
          frontDesk(
            effect,
            () => account,
            (answer) => signInHappened({ kind: "sign_in_answered", ...answer }),
            (unanswered) => signInHappened({ kind: "sign_in_unreached", ...unanswered }),
          );
          return;
        case "ask_sign_out":
          account = answers.signedOut;
          frontDesk(
            effect,
            () => answers.signedOut,
            (answer) => signInHappened({ kind: "sign_out_answered", ...answer }),
            (unanswered) => signInHappened({ kind: "sign_out_unreached", ...unanswered }),
          );
          return;
        // Over already in a Scene where the Front desk can't be reached.
        case "unanswered_in":
          answerAfter(answers.reached ? effect.seconds : 0, () =>
            (effect.asked === "start" ? happened : signInHappened)({ kind: "still_unanswered" }),
          );
          return;
        case "ask_due_in":
          answerAfter(effect.seconds, () => signInHappened({ kind: "ask_due", ask: effect.ask }));
          return;
        case "ask_groups": {
          const made: GroupMade = {
            kind: "group_made",
            group: "the-new-group",
            name: decodeURIComponent(effect.headers[groupNameHeader] ?? ""),
          };
          const [given, answered, unreached] =
            effect.ask === "groups"
              ? ([answers.groups, "groups_answered", "groups_unreached"] as const)
              : ([made, "group_made_answered", "group_made_unreached"] as const);
          frontDesk(
            effect,
            () => given,
            (answer) => signInHappened({ kind: answered, ...answer }),
            (unanswered) => signInHappened({ kind: unreached, ...unanswered }),
          );
          return;
        }
        case "start_session":
          frontDesk(
            effect,
            () => answers.sessionStart,
            ({ text }) => happened({ kind: "front_desk_answered", text }),
            () => happened({ kind: "front_desk_unreached" }),
          );
          return;
        case "ask_progress":
          frontDesk(
            effect,
            () => (progress.length > 1 ? progress.shift() : progress[0]),
            ({ text }) => happened({ kind: "progress_answered", text, at: clock.now() }),
            () => happened({ kind: "progress_unreached" }),
          );
          return;
        case "connect": {
          const { joined, lost } = answers.session;
          spoken = false;
          if (hasSaid && lost === "later") {
            answer(() => happened({ kind: "connection_closed", connection: "text", closed: "NOT_LET_IN" }));
          } else if (joined !== null) {
            answer(() => happened({ kind: "message_arrived", text: JSON.stringify(joined) }));
          }
          return;
        }
        // The mic hears nothing, so the session only tells what was said, on the text connection.
        case "record":
          if (hasSaid && refusesMic) {
            refusesMic = false;
            answer(() => happened({ kind: "recorder_failed" }));
            return;
          }
          answer(() => happened({ kind: "recorder_started", rate: MIC_RATE, at: clock.now() }));
          for (const message of unsaid) {
            told(message);
          }
          unsaid = [];
          if (!hasSaid) {
            nothingLater = clock.after(LATER, () => {
              answers.session.saidLater.forEach(told);
              if (answers.session.lost === "later") {
                answer(() => happened({ kind: "connection_closed", connection: "text", closed: "DROPPED" }));
              }
            });
          }
          hasSaid = true;
          if (answers.session.lost === "at_once") {
            answer(() => happened({ kind: "connection_closed", connection: "text", closed: "NOT_LET_IN" }));
          }
          return;
        // The session tells every Phone a Voice's new name, and that it ended; the audio connection hears nothing.
        case "tell_session":
          if (effect.connection === "text" && effect.message.kind === "name_voice") {
            told({ kind: "voice_named", voice: effect.message.voice, name: effect.message.name });
          } else if (effect.connection === "text" && effect.message.kind === "end_session") {
            told({ kind: "session_ended" });
          } else if (effect.connection === "text" && effect.message.kind === "reading_language_chosen") {
            const { language } = effect.message;
            if (hasSaid && !spoken) {
              for (const message of answers.session.said.filter(({ kind }) => kind === "bubble")) {
                told(message);
              }
              told({ kind: "session_languages", spoken: [language], here: 1, change: "joined", language, yours: true });
            }
            spoken = true;
          }
          return;
        case "end_start":
          frontDesk(
            effect,
            () => START_ENDED,
            (answer) => happened({ kind: "start_end_answered", ...answer }),
            (unanswered) => happened({ kind: "start_end_unreached", ...unanswered }),
          );
          return;
        case "ask_receipt":
          frontDesk(
            effect,
            () => answers.receipt,
            (answer) => happened({ kind: "receipt_answered", ...answer }),
            (unanswered) => happened({ kind: "receipt_unreached", ...unanswered }),
          );
          return;
        case "ask_membership":
          frontDesk(
            effect,
            () => answers.membership,
            (answer) => happened({ kind: "membership_answered", ...answer }),
            (unanswered) => happened({ kind: "membership_unreached", ...unanswered }),
          );
          return;
        case "ask_buy":
          frontDesk(
            effect,
            () => CHECKOUT,
            (answer) => signInHappened({ kind: "buy_answered", ...answer }),
            (unanswered) => signInHappened({ kind: "buy_unreached", ...unanswered }),
          );
          return;
        case "ask_refund":
          account = { ...answers.signedIn, credits: CREDITS_AFTER_REFUND, refundable: null };
          frontDesk(
            effect,
            () => REFUNDED,
            (answer) => signInHappened({ kind: "refund_answered", ...answer }),
            (unanswered) => signInHappened({ kind: "refund_unreached", ...unanswered }),
          );
          return;
        case "ask_delete_account":
          account = answers.signedOut;
          frontDesk(
            effect,
            () => DELETED,
            (answer) => signInHappened({ kind: "delete_account_answered", ...answer }),
            (unanswered) => signInHappened({ kind: "delete_account_unreached", ...unanswered }),
          );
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
        case "let_go":
          if (effect.connection === "text") {
            nothingLater();
          }
          return;
        // Each Scene opens afresh, so nothing is kept.
        case "keep_sign_in":
        case "keep_old_sign_in":
        case "forget_old_sign_in":
        case "keep_start":
        case "keep_mark":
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
        oldSignIns: [],
        menuPlace,
        popUp,
      },
      carryOut,
      opened: (draw) => {
        drawnFirst = draw;
        queueMicrotask(play);
      },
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
