import {
  after,
  type FollowingHappening,
  type FollowingMove,
  followedAtFirst,
  isPaused,
  type PageFollowed,
} from "./page/src/session/following/after";
import type { Standing } from "./page/src/session/following/place";

const SCREEN_PX = 800;
const ON_ITS_SIDE_PX = 400;
const CLOCK_PX = 59;
const BETWEEN_PX = 12;
const LINE_PX = 23;
const INVITATION_PX = 200;
const ROUNDED_PX = 1;
const NEAR_THE_END_PX = 20;

interface Drawn {
  readonly id: `${"invitation" | "bubble row"} ${number}`;
  readonly high: number;
}

interface RowRead {
  readonly id: Drawn["id"];
  readonly down: number;
}

interface Is {
  readonly connected: boolean;
  readonly underAFinger: boolean;
  readonly mayBeTheReaders: boolean;
  readonly askedForLatest: boolean;
  readonly scrolledUnderAFinger: boolean;
}

export class FollowedPhone {
  is: Is = {
    connected: true,
    underAFinger: false,
    mayBeTheReaders: false,
    askedForLatest: false,
    scrolledUnderAFinger: false,
  };
  happened: ReadonlySet<FollowingHappening["kind"]> = new Set();
  #page: PageFollowed = followedAtFirst(false);
  #drawn: readonly Drawn[] = [{ id: "invitation 0", high: INVITATION_PX }];
  #screen = SCREEN_PX;
  #scrolledTo = 0;
  #glidesTo: number | null = null;
  #waits: ReadonlySet<"went_still" | "drawn"> = new Set();
  #reads: readonly RowRead[] = [];
  #next = 0;

  constructor(bubbles: number) {
    for (let bubble = 0; bubble < bubbles; bubble += 1) {
      this.#comes(1);
    }
    this.#measures();
  }

  get isPaused(): boolean {
    return isPaused(this.#page);
  }

  get isCovered(): boolean {
    return this.#page.covered;
  }

  get hasJustChangedSize(): boolean {
    return this.#waits.has("drawn");
  }

  bubbleComes(lines: number): void {
    this.#comes(lines);
    this.#sizesChange();
  }

  rowChanges({ place, lines }: { readonly place: number; readonly lines: number }): void {
    const changes = place % this.#drawn.length;
    this.#drawn = this.#drawn.map((row, at) => (at === changes ? { ...row, high: lines * LINE_PX } : row));
    this.#sizesChange();
  }

  bubbleGoes(back: number): void {
    const goes = this.#drawn.length - 1 - back;
    this.#drawn = this.#drawn.filter((_row, at) => at === 0 || at !== goes);
    this.#sizesChange();
  }

  turns(): void {
    this.#screen = this.#screen === SCREEN_PX ? ON_ITS_SIDE_PX : SCREEN_PX;
    this.#sizesChange();
  }

  connects(connected: boolean): void {
    this.#becomes({ connected });
    this.#glidesTo = null;
    this.#sizesChange();
  }

  lands(): void {
    this.#glidesTo = null;
    this.#becomes({ underAFinger: true, mayBeTheReaders: true });
    this.#happens({ kind: "touched" });
  }

  swipes(by: number): void {
    this.#happens({ kind: "hand_moved" });
    this.readerScrolls(by);
  }

  lifts(): void {
    this.#becomes({ underAFinger: false });
    this.#happens({ kind: "lifted", isDown: false });
  }

  readerScrolls(by: number): void {
    this.#glidesTo = null;
    const was = this.#from;
    this.scrolls(by);
    this.#becomes({ mayBeTheReaders: true, askedForLatest: this.is.askedForLatest && this.#from >= was });
  }

  tapsLatest(): void {
    this.#becomes({ mayBeTheReaders: true, askedForLatest: true });
    this.#happens({ kind: "latest_tapped" });
  }

  scrollsBehindTheMenu(by: number): void {
    this.scrolls(by);
    this.#becomes({ mayBeTheReaders: true });
  }

  covers(covered: boolean): void {
    this.#happens({ kind: "covered", covered });
  }

  scrolls(by: number): void {
    const to = Math.min(this.#end, Math.max(0, this.#scrolledTo + by));
    if (to !== this.#scrolledTo) {
      this.#scrolledTo = to;
      this.#happens({ kind: "scrolled", scrolledTo: to, end: this.#end });
    }
  }

  timePasses(): void {
    if (this.#glidesTo !== null) {
      const by = this.#glidesTo - this.#scrolledTo;
      this.#glidesTo = null;
      this.scrolls(by);
      return;
    }
    this.#becomes({ mayBeTheReaders: this.is.underAFinger });
    const over = this.#waits;
    this.#waits = new Set();
    for (const kind of over) {
      this.#happens({ kind });
    }
  }

  readsOn(): void {
    const canBeRead = this.#drawn.filter(({ id }) => this.isPaused && this.#bottom(id) > this.#from + CLOCK_PX);
    this.#reads = canBeRead.map(({ id }) => ({ id, down: this.#top(id) - this.#from }));
  }

  wrongForTheReader(): string | null {
    if (this.#reads.length === 0) {
      return this.isPaused ? "following stopped, though the reader did nothing" : null;
    }
    const reads = this.#reads.find(({ id }) => this.#stands.has(id));
    if (reads === undefined) {
      return null;
    }
    const from = Math.min(this.#end, Math.max(0, this.#top(reads.id) - reads.down));
    if (!this.isPaused) {
      return this.is.askedForLatest || this.#end - from <= NEAR_THE_END_PX
        ? null
        : "the reader was thrown to the newest words";
    }
    if (this.#isAtTheEnd) {
      return "Latest shows, though the newest words are in view";
    }
    const moved = Math.round(from - this.#from);
    return Math.abs(moved) <= ROUNDED_PX ? null : `what the reader reads moved ${moved} px`;
  }

  wrongOnceStill(): string | null {
    if (this.is.underAFinger) {
      const isPulledAway = this.#reads.length > 0 && !this.isPaused;
      return isPulledAway ? "the page left the reader's place under a resting finger" : null;
    }
    if (this.#waits.size > 0 || this.#glidesTo !== null) {
      return null;
    }
    if (this.isPaused) {
      return this.is.askedForLatest ? "the reader tapped Latest, and isn't at the newest words" : null;
    }
    return this.#isAtTheEnd ? null : "the newest words are out of view";
  }

  get #from(): number {
    return this.#scrolledTo + this.#page.owed;
  }

  get #stands(): Standing["rows"] {
    const drawn = this.is.connected ? this.#drawn : this.#drawn.slice(0, 1);
    let next = 0;
    return new Map(
      drawn.map(({ id, high }) => {
        const top = next;
        next += high + BETWEEN_PX;
        return [id, { top, bottom: top + high, words: top }];
      }),
    );
  }

  get #end(): number {
    const bottoms = [...this.#stands.values()].map(({ bottom }) => bottom);
    return Math.max(0, Math.max(...bottoms) - this.#screen);
  }

  get #isAtTheEnd(): boolean {
    return this.#end - this.#from <= ROUNDED_PX;
  }

  #top(id: Drawn["id"]): number {
    return this.#stands.get(id)?.top ?? 0;
  }

  #bottom(id: Drawn["id"]): number {
    return this.#stands.get(id)?.bottom ?? 0;
  }

  #becomes(change: Partial<Is>): void {
    this.is = { ...this.is, ...change };
  }

  #comes(lines: number): void {
    this.#drawn = [...this.#drawn, { id: `bubble row ${this.#next}`, high: lines * LINE_PX }];
    this.#next += 1;
  }

  #sizesChange(): void {
    this.#scrolledTo = Math.min(this.#scrolledTo, this.#end);
    this.#happens({ kind: "resized", scrolledTo: this.#scrolledTo, end: this.#end });
  }

  #measures(): void {
    this.#happens({
      kind: "measured",
      conversing: this.is.connected,
      rows: this.#stands,
      clock: CLOCK_PX,
      scrolledTo: this.#scrolledTo,
      end: this.#end,
    });
  }

  #happens(happening: FollowingHappening): void {
    this.happened = new Set([...this.happened, happening.kind]);
    const step = after(this.#page, happening);
    this.#page = step.page;
    for (const move of step.moves) {
      this.#makes(move);
    }
  }

  #makes(move: FollowingMove): void {
    switch (move.kind) {
      case "measures":
        this.#measures();
        return;
      case "waits_until_still":
        this.#waits = new Set([...this.#waits, "went_still"]);
        return;
      case "waits_until_drawn":
        this.#waits = new Set([...this.#waits, "drawn"]);
        return;
      case "scrolls":
        this.#becomes({ scrolledUnderAFinger: this.is.underAFinger });
        this.#scrolledTo = Math.min(this.#end, Math.max(0, move.to));
        this.#happens({ kind: "stands", scrolledTo: this.#scrolledTo });
        return;
      case "scrolls_smoothly":
        this.#glidesTo = move.to;
        return;
      case "draws":
      case "glides":
        return;
    }
  }
}
