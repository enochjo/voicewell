import { sizesWatched, whenVisibleHeightMoves } from "../../world/visible_height";
import { hear, scrolledTo } from "../../world/world";
import { foundAgain, glide, type Laid, laidFrom, movedDown, type Rows, rowsIn } from "../gliding";
import type { Follower, Following } from "../hooks/following";
import { isMarkedAs, partIn } from "../session_parts";
import { moverOf } from "./mover";
import { placeKept } from "./place_kept";
import { scrollOf } from "./scroll";

export function followingOf(session: HTMLElement, { held, paused }: Follower): Following {
  const scroll = scrollOf(session);
  const kept = placeKept({ laidFrom, movedDown, foundAgain }, paused);
  let end = 0;
  let laid = laidFrom(0, new Map());

  const settle = () => {
    const rows = rowsIn(session, scroll.from());
    const conversing = partIn(session, "conversation") !== null;
    end = scroll.end();
    const from = held() ? kept.stillFrom(laid, { rows, end }) : kept.settles({ conversing, rows, end });
    const was = conversing && !isOfConversation(laid) ? onlyInvitation(laid, from) : laid;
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
    const was = laid;
    if (who === "nobody known") {
      scroll.drawsAt(was.from);
    } else if (held()) {
      laid = { ...was, from: scroll.from() };
    } else if (who === "the reader") {
      readerScrolled();
    } else {
      scroll.drawsAt(scrolledTo());
      readerScrolled();
      glide({ was, now: laid });
    }
  };
  const readerScrolled = () => {
    const by = scroll.from() - laid.from;
    laid = { ...laid, from: scroll.from() };
    kept.readerScrolled({ laid, by, end });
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
  const stopHearingHeight = whenVisibleHeightMoves(sizesChanged);
  const unheard = new AbortController();
  hear("scroll", () => (Math.abs(scroll.end() - end) >= 1 ? sizesChanged() : looks()), {
    passive: true,
    signal: unheard.signal,
  });
  settle();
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

const isOfConversation = ({ rows }: Laid) => [...rows.keys()].some((row) => isMarkedAs(row, "bubble row"));

const onlyInvitation = (was: Laid, from: number): Laid => ({
  ...was,
  from,
  rows: new Map([...was.rows].filter(([row]) => isMarkedAs(row, "invitation"))),
});
