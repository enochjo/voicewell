// The Scripted World: the Phone page's World in checks and on the try page. It plays a Scene, then answers the page as
// the Front desk and the session would, in their own records, on a clock that moves only when stepped. What the page sends
// that they couldn't take fails.

import {
  ANSWERED_WITHIN,
  type Answered,
  type AnswerTo,
  type Asked,
  type AskName,
} from "../../page/src/core/front_desk";
import { keeping, keptAfter } from "../../page/src/core/kept";
import type { Effect } from "../../page/src/core/step";
import type { Happening } from "../../page/src/core/whole_page";
import { type AccountShown, asks, type Group, type SignedOut } from "../../page/src/world/front_desk_asks";
import { type OneOf, read } from "../../page/src/world/read";
import type { FromPhone, FromRecorder, ToPhone } from "../../page/src/world/session_messages";
import type { MakeWorld, World } from "../../page/src/world/world";
import type { SteppedClock } from "./stepped_clock";

/** How the Front desk and the session answer in a Scene. */
export interface Answers {
  /** Whether the Front desk can be reached. Where it can't, the page finds that out at once. */
  readonly reached: boolean;
  /** The one ask it never answers, or null for none. */
  readonly unanswered: AskName | null;
  /** Whether the phone keeps a sign-in, to `account`; without one, Google's button signs in to it. */
  readonly signedIn: boolean;
  readonly account: AccountShown;
  readonly start: AnswerTo<"start_session">;
  /** Each answer to how a start goes, in turn, then the last again. */
  readonly progress: readonly [AnswerTo<"follow_start">, ...AnswerTo<"follow_start">[]];
  /** Each answer to asking for the ended session's Receipt, in turn, then the last again. */
  readonly receipt: readonly [AnswerTo<"see_receipt">, ...AnswerTo<"see_receipt">[]];
  readonly refund: AnswerTo<"refund">;
  readonly membership: AnswerTo<"become_a_member">;
  readonly session: Session;
}

/** What the session tells a Phone it has let in. */
export interface Session {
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

/** The keys of the one session there is, each as long as a real one: the Host key the page makes, and the Guests'. */
export const HOST_KEY = "dGhlIHNjcmlwdGVkIEhvc3Qga2V5LCAzMiBieXRlcy4=";
export const GUEST_KEY = "dGhlIHNjcmlwdGVkIEd1ZXN0IGtleSwg";
// What the session tells a Phone it lets in, to start its Recordings with.
const AUDIO_KEY = "the-audio-key";
const opensTheSession = (key: string) => key === HOST_KEY || key === GUEST_KEY;
// The number of a Group the page makes, which no Scene's own has.
const MADE_GROUP = 1000;
// The rate the mic records at, in samples a second: an iPhone's.
const MIC_RATE = 48_000;
// How long after its mic comes on, in seconds, a Phone is told what is said later: past any motion a tap sets off.
const LATER = 4;

const SIGNED_OUT: SignedOut = { kind: "signed_out", google_client_id: "the-client" };

/** The World that plays one Scene, and the phone in it. */
export interface ScriptedWorld {
  readonly made: MakeWorld;
  /** The phone stops the mic while it records, by pausing the page's audio or ending the mic's track, as a call or a lock may. */
  micStopped(): void;
}

/** The World that plays `scene` on `clock`. The page is first drawn once the Scene has played. */
export function scriptedWorld({ address, languages, answers, happenings }: Scene, clock: SteppedClock): ScriptedWorld {
  let micStopped = () => {};
  const made: MakeWorld = (happened): World => {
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
    micStopped = () => answer(() => happened({ kind: "recorder_stopped" }));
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

    // The Account signed in to, or null for none.
    let account = answers.signedIn ? answers.account : null;
    // Each of `inTurn`, one an ask, then the last again.
    const following = <Answer>(inTurn: readonly [Answer, ...Answer[]]) => {
      let at = 0;
      return () => inTurn[Math.min(at++, inTurn.length - 1)] as Answer;
    };
    // What the Front desk answers each ask, made by someone signed in where it must be.
    const frontDesk: { readonly [Name in AskName]: (asked: Asked<Name>) => AnswerTo<Name> } = {
      see_account: () => account ?? SIGNED_OUT,
      sign_in: () => {
        account = answers.account;
        return account;
      },
      sign_out: () => {
        account = null;
        return SIGNED_OUT;
      },
      make_group: ({ name }) => {
        const group: Group = { kind: "group", id: MADE_GROUP, name };
        account = account && { ...account, groups: [...account.groups, group] };
        return { kind: "group_made", group };
      },
      buy: () => ({ kind: "checkout_opened", address: "https://checkout.stripe.test/the-checkout" }),
      refund: () => {
        account = answers.refund.kind === "account_shown" ? answers.refund : account;
        return answers.refund;
      },
      delete_account: () => {
        account = null;
        return SIGNED_OUT;
      },
      start_session: () => answers.start,
      follow_start: following(answers.progress),
      end_or_cancel: () => ({ kind: "billing_stopped" }),
      see_receipt: following(answers.receipt),
      become_a_member: () => answers.membership,
    };

    // The Front desk hears `asked` as the page sent it, and answers; null for no answer.
    function frontDeskAnswers(asked: Asked): object {
      const heard = read(JSON.stringify(asked), asks[asked.kind].asked as OneOf<Asked>);
      if (
        heard === null ||
        ("host_key" in heard && heard.host_key !== HOST_KEY) ||
        ("guest_key" in heard && heard.guest_key !== GUEST_KEY) ||
        ("key" in heard && !opensTheSession(heard.key))
      ) {
        throw new Error(`The page asked the Front desk what it can't answer: ${JSON.stringify(asked)}`);
      }
      // Every ask that carries a sign-in is answered so when it is no one's.
      return "sign_in" in heard && heard.sign_in !== account?.sign_in
        ? SIGNED_OUT
        : (frontDesk[heard.kind] as (asked: Asked) => object)(heard);
    }

    function carryOut(effect: Effect): void {
      switch (effect.kind) {
        case "ask_front_desk": {
          const { asked, after } = effect;
          const answered = (text: Answered["text"]) =>
            happened({ kind: "front_desk_answered", asked, text, at: clock.now() });
          answerAfter(after, () => {
            if (!answers.reached) {
              answered(null);
            } else if (asked.kind === answers.unanswered) {
              answerAfter(ANSWERED_WITHIN, () => answered(null));
            } else {
              answered(JSON.stringify(frontDeskAnswers(asked)));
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
          if (!opensTheSession(effect.first.key)) {
            throw new Error(`The page arrived with a key that lets no one in: ${effect.first.key}`);
          }
          languageSaid = false;
          sessionTells({ kind: "let_in", audio_key: AUDIO_KEY });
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
        case "tell_session":
          sessionTold(effect.message);
          return;
        case "copy":
          answer(() => happened({ kind: "link_copied" }));
          return;
        case "let_go":
          if (effect.connection === "text") {
            nothingLater();
          }
          return;
        // Each Scene opens afresh, so nothing is kept, and the address, which names the Scene, stays.
        case "keep":
        case "forget_key":
        case "leave_invite":
        // The session hears no sound.
        case "send_audio":
        // Stripe's Checkout page and the share sheet open outside the page, and tell it nothing.
        case "open_checkout":
        case "close_checkout":
        case "share":
          return;
      }
    }

    function sessionTold(message: FromPhone | FromRecorder): void {
      switch (message.kind) {
        // It tells every Phone a Voice's new name.
        case "name_voice":
          sessionTells({ kind: "voice_named", voice: message.voice, name: message.name });
          return;
        case "language_chosen":
          if (hasSaid && !languageSaid) {
            answers.session.said.forEach(sessionTells);
          }
          languageSaid = true;
          return;
        case "tapped_to_record":
          if (message.audio_key !== AUDIO_KEY) {
            throw new Error(`The page recorded with a key it wasn't told: ${message.audio_key}`);
          }
          return;
        // The page lets go of a session its Host ends, and no timing is asked of it here.
        case "end_session":
        case "timing_check_answered":
        // Sent only as the page connects.
        case "arrived":
          return;
      }
    }

    return {
      opening: {
        address: new URL(address, window.location.href).href,
        languages: languages ?? navigator.languages,
        kept: answers.signedIn ? keptAfter(null, keeping({ signIn: answers.account.sign_in })) : null,
      },
      carryOut,
      opened: (draw) => {
        drawnFirst = draw;
        queueMicrotask(play);
      },
      newKey: () => HOST_KEY,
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
  return { made, micStopped: () => micStopped() };
}
