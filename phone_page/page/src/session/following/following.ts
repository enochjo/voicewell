import { sizesWatched, whenVisibleHeightMoves } from "../../world/visible_height";
import { hear, scrolledTo } from "../../world/world";
import { glide, type Laid, laidFrom, movedDown, type Rows, rowsIn } from "../gliding";
import type { Follower, Following } from "../hooks/following";
import { isMarkedAs, partIn } from "../session_parts";
import { moverOf } from "./mover";
import { placeKept } from "./place_kept";
import { scrollOf } from "./scroll";

export function followingOf(session: HTMLElement, { held, paused }: Follower): Following {
  const isConversing = () => partIn(session, "conversation") !== null;
  const scroll = scrollOf(session);
  const kept = placeKept(isConversing(), paused);
  let end = scroll.end();
  scroll.scrollsTo(end);
  let laid = laidFrom(end, rowsIn(session, scroll.from()));

  const settle = () => {
    const begins = kept.begins(isConversing());
    const rows = rowsIn(session, scroll.from());
    end = scroll.end();
    const from = kept.isTheNewest() && !held() ? end : Math.min(end, Math.max(0, stillFrom(laid, rows)));
    const was = begins ? onlyInvitation(laid, from) : laid;
    if (mover.hasThePage()) {
      scroll.drawsAt(from);
    } else {
      scroll.scrollsTo(from);
    }
    laid = laidFrom(from, rows);
    glide({ was, now: laid });
    watch(rows);
  };
  const looks = () => {
    if (!scroll.wasMoved(scroll.end())) {
      return;
    }
    const who = mover.scrolled();
    if (held()) {
      laid = { ...laid, from: scroll.from() };
      return;
    }
    switch (who) {
      case "nobody known":
        scroll.drawsAt(laid.from);
        return;
      case "the reader":
        readerScrolled();
        return;
      case "the reader all along":
        scroll.drawsAt(scrolledTo());
        glide({ was: laid, now: readerScrolled() });
        return;
    }
  };
  const readerScrolled = () => {
    const by = scroll.from() - laid.from;
    laid = { ...laid, from: scroll.from() };
    kept.scrolled({ by, left: end - laid.from });
    return laid;
  };

  const mover = moverOf(() => {
    kept.rested();
    settle();
  });
  const sizesChanged = () => {
    mover.sizesChanged();
    looks();
    settle();
  };
  const sizes = sizesWatched(sizesChanged);
  const watch = (rows: Rows) =>
    sizes.watch([session, ...session.children, ...[...rows.keys()].map((row) => partIn(row, "bubble") ?? row)]);
  watch(laid.rows);
  const stopHearingHeight = whenVisibleHeightMoves(sizesChanged);
  const unheard = new AbortController();
  hear("scroll", () => (Math.abs(scroll.end() - end) >= 1 ? sizesChanged() : looks()), {
    passive: true,
    signal: unheard.signal,
  });
  return {
    settle,
    goesToLatest: () => {
      kept.latestAsked();
      mover.readerAsks();
      scroll.glidesTo(end);
    },
    stop: () => {
      mover.stop();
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
