import type { AnswerTo, Asked, AskName } from "../page/src/core/front_desk";
import type { AccountShown, SignedOut, SignInMark, SpeechModelsOffered } from "../page/src/wire/front_desk_asks";
import { named } from "../page/src/wire/read";
import { aReceipt, everyRoomBusy, SAMS_SIGN_IN, samsAccount, signedOut } from "../played_page";
import { GroupsKept } from "./groups_kept";
import { may, type Possible, seldom } from "./possible";
import { ON_THEIR_OWN_MACHINE, ON_VOICEWELL_STREAM, SessionsHosted } from "./sessions_hosted";

interface Way<Name extends AskName = AskName> {
  readonly says: string;
  readonly answer: () => AnswerTo<Name> | null;
}

type Ways = { readonly [Name in AskName]: (asked: Asked<Name>) => readonly Way<Name>[] };

export interface DeskGiven {
  readonly isOwnMachine: boolean;
  readonly isTranslated: boolean;
  readonly sellsCredits: boolean;
}

const SIGNED_OUT = "they are signed out";

const dollars = (amount: number) => (amount === 0 ? null : `$${amount}.00`);

const only = <Answer>(says: string, answer: () => Answer) => [{ says, answer }];

const sizes = (ctc: "1B" | "3B", llm: "1B" | "7B") => ({ kind: "speech_models", ctc, llm }) as const;
const card = { kind: "card_offered", name: "L4", memory_gb: 24, hourly_price: "$0.80" } as const;
const OFFERED: SpeechModelsOffered = {
  kind: "speech_models_offered",
  usual: sizes("3B", "1B"),
  pairs: [
    { kind: "pair_offered", speech_models: sizes("1B", "1B"), cards: [card] },
    { kind: "pair_offered", speech_models: sizes("1B", "7B"), cards: [] },
    { kind: "pair_offered", speech_models: sizes("3B", "1B"), cards: [card, card] },
    { kind: "pair_offered", speech_models: sizes("3B", "7B"), cards: [] },
  ],
};

export class PlayedFrontDesk {
  readonly sessions: SessionsHosted;
  readonly #isOwnMachine: boolean;
  readonly #sellsCredits: boolean;
  readonly #groups: GroupsKept;
  #marks: readonly SignInMark[] = [SAMS_SIGN_IN];
  #marksGiven = 1;
  #refundable = 5;
  #refunded = 0;
  #refundsOnDeletion: readonly (string | null)[] = [];
  readonly #creditsTold = new Map<string, number>();

  readonly #ways: Ways = {
    see_account: ({ sign_in }) =>
      sign_in === null ? only(SIGNED_OUT, () => this.#out) : only("shown", () => this.#shown(sign_in)),
    sign_in: () => [
      { says: "signed in", answer: () => this.#signIn() },
      { says: "Google's word isn't taken", answer: () => this.#out },
    ],
    sign_out: ({ sign_in }) =>
      only("signed out", () => {
        this.#marks = this.#isOwnMachine ? this.#marks : this.#marks.filter((each) => each !== sign_in);
        return this.#out;
      }),
    make_group: ({ name }) => only("made", () => ({ kind: "group_made", group: this.#groups.make(name) })),
    delete_voice: ({ sign_in, group, voice }) =>
      this.#shownAfter(sign_in, () => this.#groups.deleteVoice({ group, voice })),
    say_whose_voice: ({ sign_in, group, voice, mine }) =>
      this.#shownAfter(sign_in, () => this.#groups.claimVoice({ group, voice }, mine ? "yours" : "nobodys")),
    remove_member: ({ sign_in, group, account, group_may_go: mayGo }) =>
      this.#shownAfter(sign_in, () => this.#groups.remove({ group, account, mayGo })),
    see_speech_models: () =>
      this.#isOwnMachine
        ? only("not offered", () => ({ kind: "speech_models_not_offered" }))
        : only("offered", () => OFFERED),
    start_session: (asked) => this.#start(asked),
    follow_start: ({ key }) => {
      const answer = this.sessions.progress(key);
      return only(answer.kind.replaceAll("_", " "), () => answer);
    },
    end_or_cancel: ({ host_key }) =>
      only("ended", () => {
        this.sessions.end(host_key);
        return { kind: "billing_stopped" };
      }),
    become_a_member: ({ guest_key }) => {
      const group = this.sessions.openTo(guest_key);
      if (group === null) {
        return only("refused", () => ({ kind: "membership_refused", why: "Its session is over." }));
      }
      return only("a Member now", () => {
        this.#groups.join(group);
        return { kind: "became_a_member", group };
      });
    },
    refund: ({ sign_in, amount }) => {
      if (this.#owesForASession()) {
        return only("end the session first", () => ({ kind: "end_session_first" }));
      }
      if (amount !== dollars(this.#refundable)) {
        return only("the amount has changed", () => ({ kind: "refundable_changed", account: this.#shown(sign_in) }));
      }
      return this.#shownAfter(sign_in, () => {
        this.#refunded += this.#refundable;
        this.#refundable = 0;
      });
    },
    delete_account: ({ sign_in, refundable }) => {
      if (this.#owesForASession()) {
        return only("end the session first", () => ({ kind: "end_session_first" }));
      }
      if (refundable !== dollars(this.#refundable)) {
        return only("the amount has changed", () => ({ kind: "refundable_changed", account: this.#shown(sign_in) }));
      }
      return only("deleted", () => {
        this.#refundsOnDeletion = [...this.#refundsOnDeletion, dollars(this.#refundable)];
        this.#groups.leaveAll();
        this.#refundable = 0;
        this.#refunded = 0;
        this.#marks = [];
        return this.#out;
      });
    },
    see_receipt: ({ host_key }) => {
      const receipt = this.sessions.receipt(host_key);
      return only(receipt.kind.replaceAll("_", " "), () => receipt);
    },
  };

  constructor({ isOwnMachine, isTranslated, sellsCredits }: DeskGiven) {
    this.#isOwnMachine = isOwnMachine;
    this.#sellsCredits = sellsCredits;
    this.#groups = new GroupsKept({ hasMembers: !isOwnMachine });
    this.sessions = new SessionsHosted({
      kind: isOwnMachine ? ON_THEIR_OWN_MACHINE : ON_VOICEWELL_STREAM,
      isTranslated,
    });
  }

  get refundsOnDeletion(): readonly (string | null)[] {
    return this.#refundsOnDeletion;
  }

  timesToldBy(credits: string): number {
    return this.#creditsTold.get(credits) ?? 0;
  }

  waysToAnswer(asked: Asked): readonly Way[] {
    const mark = "sign_in" in asked ? asked.sign_in : null;
    return mark === null || this.#marks.includes(mark) ? this.#waysFor(asked) : only(SIGNED_OUT, () => this.#out);
  }

  mayHappen(): readonly Possible[] {
    const runsOut = may({ sort: "a sign-in runs out", says: "their sign-in runs out" }, () => {
      this.#marks = [];
    });
    const pays = may({ sort: "they bought Credits", says: "Stripe says they paid for $10 of Credits" }, () => {
      this.#refundable += 10;
    });
    return [
      ...(this.#isOwnMachine ? [] : [pays]),
      ...this.sessions.mayHappen(),
      ...this.#groups.mayHappen(),
      ...this.#groups.theirs.flatMap((group) => this.sessions.mayStartElsewhere(group)),
      ...(this.#marks.length === 0 ? [] : [seldom(runsOut)]),
    ];
  }

  get #out(): SignedOut {
    return this.#isOwnMachine ? { kind: "signed_out", signs_in: { kind: "by_host_link" } } : signedOut;
  }

  #waysFor<Name extends AskName>(asked: Asked<Name>): readonly Way<Name>[] {
    const name: Name = asked.kind;
    return this.#ways[name](asked);
  }

  #start({ group: wanted, host_key }: Asked<"start_session">): readonly Way<"start_session">[] {
    const group = this.#groups.theirs.find(({ id }) => id === wanted);
    if (group === undefined) {
      return only("not a Member", () => ({ kind: "not_a_member" }));
    }
    const over = this.sessions.endedBeforeStart(group, host_key);
    if (over !== null) {
      return only("ended before it started", () => over);
    }
    const whileOn = this.sessions.startedWhileOn(group, host_key);
    if (whileOn !== null) {
      return only(`${whileOn.kind.replaceAll("_", " ")}, as one is on`, () => whileOn);
    }
    const started = only("started", () => this.sessions.start(group, host_key));
    return this.#isOwnMachine ? started : [...started, { says: "no GPU", answer: () => everyRoomBusy }];
  }

  #owesForASession(): boolean {
    return this.sessions.hasOpenTabOf("this phone", "their other phone");
  }

  #signIn(): AccountShown {
    this.#marksGiven += 1;
    const mark = named<SignInMark>(`sign-in-mark-${this.#marksGiven}`);
    this.#marks = [...this.#marks, mark];
    return this.#shown(mark);
  }

  #shownAfter(mark: SignInMark, does: () => void) {
    return only("done", () => {
      does();
      return this.#shown(mark);
    });
  }

  #shown(mark: SignInMark): AccountShown {
    const { theirs: groups, members, voices } = this.#groups;
    const times = this.#creditsTold.size + 1;
    const credits = `$${times}.00`;
    this.#creditsTold.set(credits, times);
    const shown = samsAccount({
      credits,
      sign_in: mark,
      groups,
      members,
      voices,
      refundable: dollars(this.#refundable),
      refunded: dollars(this.#refunded),
      receipts: this.#refunded === 0 ? [] : [aReceipt],
      buy_offers: this.#sellsCredits ? [{ kind: "buy_offer", pays: "$12", gets: "$10" }] : [],
    });
    return this.#isOwnMachine ? { ...shown, money: null } : shown;
  }
}
