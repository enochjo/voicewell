import { sizesWatched, whenVisibleHeightMoves } from "../world/visible_height";
import { hear, scrolledTo } from "../world/world";
import { glide, type Laid, laidFrom, movedDown, type Rows, rowsIn } from "./gliding";
import type { Following } from "./hooks/following";
import { readersHand } from "./readers_hand";
import { scrollOf } from "./scroll";
import { isMarkedAs, partIn } from "./session_parts";

const JITTER = 4;
const AT_THE_END = 20;

export function followingOf(session: HTMLElement, held: () => boolean): Following {
  const isConversing = () => partIn(session, "conversation") !== null;
  const scroll = scrollOf(session);
  let following = true;
  let conversing = isConversing();
  let end = scroll.end();
  scroll.goesTo(end);
  let laid = laidFrom(end, rowsIn(session, scroll.from()));

  const atTheNewest = () => following && !held();
  const settle = () => {
    if (hand.isOn() && !browserMoved()) {
      hearScroll();
    }
    const wasConversing = conversing;
    conversing = isConversing();
    const begins = conversing && !wasConversing;
    following ||= begins;
    const rows = rowsIn(session, scroll.from());
    end = scroll.end();
    const from = atTheNewest() ? end : Math.min(end, Math.max(0, stillFrom(laid, rows)));
    const was = begins ? onlyInvitation(laid, from) : laid;
    scroll.goesTo(from);
    laid = laidFrom(from, rows);
    glide({ was, now: laid });
    watch(rows);
  };
  const browserMoved = () => {
    const grew = scroll.end() - end;
    return hand.isOn() ? grew < 0 && scrolledTo() >= end + grew - 1 : Math.abs(grew) >= 1;
  };
  const hearScroll = () => {
    scroll.keepsWithin(end);
    const by = scroll.movedBy();
    if (by === 0) {
      return;
    }
    if (held() && !hand.isOn()) {
      laid = { ...laid, from: scroll.from() };
    } else if (hand.scrolled() === "by the browser") {
      scroll.goesTo(laid.from);
    } else {
      readerScrolled(by);
    }
  };
  const readerScrolled = (by: number) => {
    scroll.drags(true);
    laid = { ...laid, from: scroll.from() };
    if (!held()) {
      const left = end - laid.from;
      following = following ? left <= JITTER : by > 0 && left <= AT_THE_END;
    }
  };

  const hand = readersHand(() => {
    scroll.drags(false);
    settle();
  });
  const sizesChanged = () => {
    hand.sizesChanged();
    settle();
  };
  const sizes = sizesWatched(sizesChanged);
  const watch = (rows: Rows) => sizes.watch([session, ...[...rows.keys()].map((row) => partIn(row, "bubble") ?? row)]);
  watch(laid.rows);
  const stopHearingHeight = whenVisibleHeightMoves(sizesChanged);
  const unheard = new AbortController();
  hear("scroll", () => (browserMoved() ? sizesChanged() : hearScroll()), { passive: true, signal: unheard.signal });
  return {
    settle,
    stop: () => {
      hand.stop();
      sizes.stop();
      stopHearingHeight();
      unheard.abort();
    },
  };
}

function stillFrom(laid: Laid, rows: Rows): number {
  const [firstInView] = [...laid.rows].filter(([row, { bottom }]) => bottom > laid.from && rows.has(row));
  return firstInView === undefined ? laid.from : laid.from + movedDown(firstInView[0], { was: laid, rows });
}

const onlyInvitation = (was: Laid, from: number): Laid => ({
  ...was,
  from,
  rows: new Map([...was.rows].filter(([row]) => isMarkedAs(row, "invitation"))),
});
