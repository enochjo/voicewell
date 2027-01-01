import { ANSWERED_WITHIN_SECONDS, type AskEffect, type Asked } from "../page/src/core/front_desk";
import type { Happened, Happening } from "../page/src/core/happening";
import type { PlayedFrontDesk } from "./front_desk";
import { helps, may, type Possible, seldom } from "./possible";

interface Waiting {
  readonly asked: Asked;
  readonly askedAt: number;
  readonly says: string;
  readonly givesUpAt: number;
  readonly onItsWay: { readonly text: string | null } | null;
}

interface Due {
  readonly at: number;
  readonly says: string;
  readonly comes:
    | { readonly kind: "ask"; readonly asked: Asked }
    | { readonly kind: "happens"; readonly what: Happening };
}

const A_MOMENT = 0.001;

const isAnEnd = ({ kind }: Asked) => kind === "end_or_cancel";

export class AsksWaiting {
  now = 0;
  readonly #desk: PlayedFrontDesk;
  readonly #happened: Happened;
  #waiting: readonly Waiting[] = [];
  #dues: readonly Due[] = [];

  constructor(desk: PlayedFrontDesk, happened: Happened) {
    this.#desk = desk;
    this.#happened = happened;
  }

  ask({ asked, after }: Pick<AskEffect, "asked" | "after">): void {
    if (after > 0) {
      const says = `it is time to ask again: ${saying(asked)}`;
      this.#dues = [...this.#dues, { at: this.now + after, says, comes: { kind: "ask", asked } }];
      return;
    }
    const givesUpAt = this.now + ANSWERED_WITHIN_SECONDS;
    this.#waiting = [...this.#waiting, { asked, askedAt: this.now, says: saying(asked), givesUpAt, onItsWay: null }];
  }

  later(seconds: number, what: Happening): void {
    const says = `${seconds} seconds pass: ${what.kind.replaceAll("_", " ")}`;
    this.#dues = [...this.#dues, { at: this.now + seconds, says, comes: { kind: "happens", what } }];
  }

  shut(): void {
    for (const { asked, onItsWay } of this.#waiting) {
      if (isAnEnd(asked) && onItsWay === null) {
        this.#desk.waysToAnswer(asked)[0]?.answer();
      }
    }
    this.#waiting = [];
    this.#dues = [];
  }

  mayHappen(): readonly Possible[] {
    return [...this.#waiting.flatMap((each) => this.#mayBeAnswered(each)), ...this.#timeMayPass()];
  }

  #mayBeAnswered(each: Waiting): readonly Possible[] {
    const { asked, says: what, onItsWay } = each;
    const lost = may({ sort: "no answer", says: `no answer to: ${what}` }, () => this.#arrives(each, null));
    if (onItsWay !== null) {
      const late = may({ sort: "an answer", says: `the late answer comes to: ${what}` }, () =>
        this.#arrives(each, onItsWay.text),
      );
      return [helps(late), lost];
    }
    const ways = this.#desk
      .waysToAnswer(asked)
      .map(({ says, answer }) =>
        may({ sort: "an answer", says: `${what}: ${says}` }, () => this.#arrives(each, written(answer()))),
      );
    const slow = may({ sort: "a slow answer", says: `the answer is slow to come to: ${what}` }, () => {
      const [way] = this.#desk.waysToAnswer(asked);
      const answered = { ...each, onItsWay: { text: written(way?.answer() ?? null) } };
      this.#waiting = this.#waiting.map((other) => (other === each ? answered : other));
    });
    return [...ways.slice(0, 1).map(helps), ...ways.slice(1), seldom(slow), lost];
  }

  #arrives(each: Waiting, text: string | null): void {
    const { asked, askedAt } = each;
    this.now += A_MOMENT;
    this.#waiting = this.#waiting.filter((other) => other !== each);
    this.#happened({ kind: "front_desk_answered", asked, text, askedAt, at: this.now });
  }

  #timeMayPass(): readonly Possible[] {
    const at = Math.min(...this.#dues.map((each) => each.at), ...this.#waiting.map(({ givesUpAt }) => givesUpAt));
    const due = this.#dues.find((each) => each.at === at);
    const waiting = this.#waiting.find(({ givesUpAt }) => givesUpAt === at);
    if (due !== undefined) {
      return [helps(may({ sort: "time passes", says: due.says }, () => this.#comes(due)))];
    }
    return waiting === undefined
      ? []
      : [
          may(
            { sort: "time passes", says: `${ANSWERED_WITHIN_SECONDS} seconds pass with no answer to: ${waiting.says}` },
            () => {
              this.#passesTo(at);
              this.#arrives(waiting, null);
            },
          ),
        ];
  }

  #passesTo(at: number): void {
    this.now = Math.max(this.now, at);
  }

  #comes(due: Due): void {
    this.#passesTo(due.at);
    this.#dues = this.#dues.filter((each) => each !== due);
    if (due.comes.kind === "ask") {
      this.ask({ asked: due.comes.asked, after: 0 });
    } else {
      this.#happened(due.comes.what);
    }
  }
}

const written = (answer: object | null) => (answer === null ? null : JSON.stringify(answer));

const UNSAID: ReadonlySet<string> = new Set(["kind", "sign_in", "host_key", "guest_key", "key", "google_id_token"]);

function saying(asked: Asked): string {
  const which = Object.entries(asked)
    .filter(([name, value]) => !UNSAID.has(name) && typeof value !== "object")
    .map(([name, value]) => `${name} ${value}`);
  return [asked.kind.replaceAll("_", " "), ...which].join(", ");
}
