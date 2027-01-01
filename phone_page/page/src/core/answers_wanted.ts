import type { SignInMark } from "../wire/front_desk_asks";
import type { GuestKey, HostKey } from "../wire/keys";
import {
  type Answered,
  type AnsweredTo,
  type AnswerTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  type Asked,
  type AskName,
  answerIn,
  askingLater,
  askingToEnd,
} from "./front_desk";
import type { WholePage } from "./held";
import { keyOf } from "./place";
import { isAskAnew, type SignInState } from "./sign_in";

interface BelongsTo<Ask> {
  readonly isWanted: (page: WholePage, asked: Ask) => boolean;
  readonly cleansUp: (asked: Ask) => readonly AskEffect[];
}

interface Rule<Name extends AskName> {
  readonly of: BelongsTo<Asked<Name>>;
  readonly unanswered: typeof IS_TOLD | AskedAgain;
}

interface AskedAgain {
  readonly kind: "asked_again";
  readonly while: (page: WholePage, answered: AnsweredTo) => boolean;
}

const IS_TOLD = { kind: "is_told" } as const;

const askedAgainWhile = (isStillNeeded: AskedAgain["while"]): AskedAgain => ({
  kind: "asked_again",
  while: isStillNeeded,
});

const ASKED_AGAIN = askedAgainWhile(() => true);

const nothing = () => [];

function isHeld(signIn: SignInState, mark: SignInMark | null): boolean {
  switch (signIn.kind) {
    case "checking":
      return signIn.mark === mark;
    case "signed_in":
      return signIn.sign_in === mark;
    case "signed_out":
    case "signing_in":
      return false;
  }
}

const theSignIn: BelongsTo<{ readonly sign_in: SignInMark | null }> = {
  isWanted: ({ signIn }, { sign_in }) => isHeld(signIn, sign_in),
  cleansUp: nothing,
};

const theSigningIn: BelongsTo<Asked<"sign_in">> = {
  isWanted: ({ signIn }, { google_id_token }) => signIn.kind === "signing_in" && signIn.idToken === google_id_token,
  cleansUp: nothing,
};

const theSignInInThatSession: BelongsTo<{ readonly sign_in: SignInMark; readonly guest_key: GuestKey }> = {
  isWanted: ({ place, signIn }, { sign_in, guest_key }) =>
    isHeld(signIn, sign_in) && place.kind === "in_session" && place.session.guest_key === guest_key,
  cleansUp: nothing,
};

const isStartingUp = ({ place }: WholePage, key: Asked<"follow_start">["key"]) =>
  place.kind === "starting_up" && keyOf(place.session) === key;

const theStart: BelongsTo<{ readonly host_key: HostKey }> = {
  isWanted: (page, { host_key }) => isStartingUp(page, host_key),
  cleansUp: ({ host_key }) => [askingToEnd(host_key)],
};

const theKeyFollowed: BelongsTo<Asked<"follow_start">> = {
  isWanted: (page, { key }) => isStartingUp(page, key),
  cleansUp: nothing,
};

const theSessionEnded: BelongsTo<{ readonly host_key: HostKey }> = {
  isWanted: ({ place }, { host_key }) =>
    place.kind === "session_ended" && place.was.kind === "hosted" && place.was.hostKey === host_key,
  cleansUp: nothing,
};

const nobody: BelongsTo<unknown> = { isWanted: () => false, cleansUp: nothing };

const anyone: BelongsTo<unknown> = { isWanted: () => true, cleansUp: nothing };

const RULES = {
  see_account: {
    of: theSignIn,
    unanswered: askedAgainWhile(
      ({ signIn }, answered) =>
        signIn.kind === "checking" || (signIn.kind === "signed_in" && isAskAnew(signIn, answered)),
    ),
  },
  see_speech_models: {
    of: theSignIn,
    unanswered: askedAgainWhile(({ signIn }) => signIn.kind === "signed_in" && signIn.offered === null),
  },
  sign_in: { of: theSigningIn, unanswered: ASKED_AGAIN },
  sign_out: { of: nobody, unanswered: IS_TOLD },
  make_group: { of: theSignIn, unanswered: IS_TOLD },
  become_a_member: { of: theSignInInThatSession, unanswered: IS_TOLD },
  say_whose_voice: { of: theSignIn, unanswered: IS_TOLD },
  delete_voice: { of: theSignIn, unanswered: IS_TOLD },
  remove_member: { of: theSignIn, unanswered: IS_TOLD },
  refund: { of: theSignIn, unanswered: IS_TOLD },
  delete_account: { of: theSignIn, unanswered: IS_TOLD },
  start_session: { of: theStart, unanswered: IS_TOLD },
  follow_start: { of: theKeyFollowed, unanswered: ASKED_AGAIN },
  end_or_cancel: { of: anyone, unanswered: ASKED_AGAIN },
  see_receipt: { of: theSessionEnded, unanswered: ASKED_AGAIN },
} as const satisfies { readonly [Name in AskName]: Rule<Name> };

const rules: { readonly [Name in AskName]: Rule<Name> } = RULES;

type NoAnswer<Name extends AskName> = (typeof RULES)[Name]["unanswered"] extends AskedAgain ? never : null;

export interface WantedAnswer<Name extends AskName = AskName> extends AnsweredTo<Name> {
  readonly answer: AnswerTo<Name> | NoAnswer<Name>;
}

type Judged =
  | { readonly kind: "wanted"; readonly answered: WantedAnswer }
  | { readonly kind: "done_instead"; readonly effects: readonly AskEffect[] };

export function judged<Name extends AskName>(page: WholePage, answered: Answered<Name>): Judged {
  const { asked, text, askedAt, at } = answered;
  const name: Name = asked.kind;
  const { of, unanswered } = rules[name];
  if (!of.isWanted(page, asked)) {
    return { kind: "done_instead", effects: of.cleansUp(asked) };
  }
  const answer = answerIn(name, text);
  if (answer === null && unanswered.kind === "asked_again") {
    const again = unanswered.while(page, answered) ? [askingLater(asked, ASKED_AGAIN_AFTER_SECONDS)] : [];
    return { kind: "done_instead", effects: again };
  }
  return { kind: "wanted", answered: { asked, askedAt, at, answer } };
}

export type AnswerHandlers<Name extends AskName, Held, Takes, Handled = never> = {
  readonly [Each in Name]: (
    held: Held,
    answer: Exclude<WantedAnswer<Each>["answer"], Handled>,
    to: AnsweredTo<Each>,
  ) => Takes;
};

interface Answering<Name extends AskName, Held, Takes, Handled extends AnswerTo<AskName>> {
  readonly handlers: AnswerHandlers<Name, Held, Takes, Handled>;
  readonly handled: readonly Handled["kind"][];
}

export function onAnswer<Name extends AskName, Held, Takes, Handled extends AnswerTo<AskName>>(
  { handlers, handled }: Answering<Name, Held, Takes, Handled>,
  held: Held,
  answered: WantedAnswer,
): Takes | null {
  if (!isOfAsk(handlers, answered)) {
    return null;
  }
  const name: Name = answered.asked.kind;
  const { answer } = answered;
  return isLeft(answer, handled) ? handlers[name](held, answer, answered) : null;
}

function isOfAsk<Name extends AskName>(
  handlers: Readonly<Record<Name, unknown>>,
  answered: WantedAnswer,
): answered is WantedAnswer<Name> {
  return answered.asked.kind in handlers;
}

function isLeft<Answer extends AnswerTo<AskName> | null, Handled extends AnswerTo<AskName>>(
  answer: Answer,
  handled: readonly Handled["kind"][],
): answer is Exclude<Answer, Handled> {
  return answer === null || !handled.includes(answer.kind);
}
