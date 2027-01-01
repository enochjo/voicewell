import { accountShown } from "../page/src/core/account";
import type { AskName } from "../page/src/core/front_desk";
import type { PageHeld } from "../page/src/core/held";
import type { SignInMark } from "../page/src/wire/front_desk_asks";
import { answerTo } from "./happenings";
import type { JustHappened } from "./phone";

interface News {
  readonly of: SignInMark;
  readonly credits: string | null;
  readonly askedAt: number;
  readonly at: number;
}

function newsIn({ happening }: JustHappened): News | null {
  if (happening.kind !== "front_desk_answered") {
    return null;
  }
  const { asked, askedAt, at } = happening;
  const answer = answerTo(happening);
  if (answer?.kind === "group_made" && asked.kind === "make_group") {
    return { of: asked.sign_in, credits: null, askedAt, at };
  }
  const shown = answer?.kind === "refundable_changed" ? answer.account : answer;
  return shown?.kind === "account_shown"
    ? { of: shown.sign_in, credits: shown.money?.credits ?? null, askedAt, at }
    : null;
}

const CHANGES_NOTHING: ReadonlySet<AskName> = new Set(["see_account", "delete_account"]);

const SEEN_AFTER_NO_ANSWER: ReadonlySet<AskName> = new Set([
  "refund",
  "delete_account",
  "delete_voice",
  "remove_member",
]);

function toBeSeenSince({ happening }: JustHappened, mark: SignInMark | null): number {
  if (happening.kind !== "front_desk_answered" || answerTo(happening) !== null) {
    return 0;
  }
  const { asked, askedAt, at } = happening;
  if (!("sign_in" in asked) || asked.sign_in !== mark) {
    return 0;
  }
  return asked.kind === "see_account" ? askedAt : SEEN_AFTER_NO_ANSWER.has(asked.kind) ? at : 0;
}

const creditsOn = (page: PageHeld) => accountShown(page)?.money?.credits ?? null;

export function asksAnewOnce(): (just: JustHappened) => string | null {
  let onTheirWay: readonly number[] = [];
  return (just) => {
    const { happening, effects } = just;
    if (happening.kind !== "front_desk_answered") {
      return null;
    }
    const { asked, askedAt, at } = happening;
    onTheirWay = onTheirWay.filter((since) => asked.kind !== "see_account" || since > askedAt);
    const asksAnew = effects.some((effect) => effect.kind === "ask_front_desk" && effect.asked.kind === "see_account");
    if (newsIn(just) === null || !asksAnew) {
      return null;
    }
    const isNeedless = asked.kind !== "make_group" && onTheirWay.some((since) => since > askedAt);
    onTheirWay = [...onTheirWay, at];
    return isNeedless ? `it asked again, with ${onTheirWay.length} such asks on their way at once` : null;
  };
}

export class AccountTold {
  #of: SignInMark | null = null;
  #toldSince = 0;
  #askedAt: ReadonlyMap<string, number> = new Map();

  sees(just: JustHappened): void {
    const news = newsIn(just);
    if (news === null) {
      this.#toldSince = Math.max(this.#toldSince, toBeSeenSince(just, this.#of));
      return;
    }
    const { of, credits, askedAt, at } = news;
    const { before, happening, phone } = just;
    if (accountShown(before) === null) {
      this.#of = of;
      this.#toldSince = askedAt;
    }
    if (of !== this.#of) {
      return;
    }
    if (credits !== null) {
      this.#askedAt = new Map([...this.#askedAt, [credits, askedAt]]);
    }
    const isAllShown = credits !== null && credits === creditsOn(phone.page);
    const isOnlyToldOf = happening.kind === "front_desk_answered" && CHANGES_NOTHING.has(happening.asked.kind);
    this.#toldSince = Math.max(this.#toldSince, isAllShown || isOnlyToldOf ? askedAt : at);
  }

  isOldOn(page: PageHeld): boolean {
    const askedAt = this.#askedAt.get(creditsOn(page) ?? "");
    return askedAt !== undefined && askedAt < this.#toldSince;
  }
}
