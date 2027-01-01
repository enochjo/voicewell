import { tokenNumber } from "../../look/token_values";
import { clock } from "../../world/clock";
import { sizesWatched, whenVisibleHeightMoves } from "../../world/visible_height";
import { hear, scrolledTo, scrollTo } from "../../world/world";
import { glide, laidFrom, type Rows, rowsIn, wordsDown } from "../gliding";
import type { Follower, Following } from "../hooks/following";
import { isMarkedAs, partIn, rowId } from "../session_parts";
import { after, type FollowingHappening, type FollowingMove, followedAtFirst, isPaused } from "./after";
import type { Measured, Standing } from "./place";
import { wordsIn } from "./words_read";

const STILL_FOR_SECONDS = 0.2;
const BROWSERS_FRAMES = 2;

export function followingOf(session: HTMLElement, { held, paused }: Follower): Following {
  let page = followedAtFirst(held);
  const drawn = rowsDrawn(session);
  let stopWaiting: () => void = () => undefined;
  let stopDrawing: () => void = () => undefined;

  const at = () => {
    const { bottom } = session.getBoundingClientRect();
    const end = bottom + scrolledTo() + page.owed - tokenNumber("--visible-height");
    return { scrolledTo: scrolledTo(), end: Math.max(0, end) };
  };
  const happened = (happening: FollowingHappening) => {
    const step = after(page, happening);
    if (isPaused(step.page) !== isPaused(page)) {
      paused(isPaused(step.page));
    }
    page = step.page;
    for (const move of step.moves) {
      makes(move);
    }
  };
  const makes = (move: FollowingMove) => {
    switch (move.kind) {
      case "measures":
        return measures();
      case "waits_until_still":
        stopWaiting();
        stopWaiting = onceStill(() => happened({ kind: "went_still" }));
        return;
      case "waits_until_drawn":
        stopDrawing();
        stopDrawing = afterFrames(BROWSERS_FRAMES, () => happened({ kind: "drawn" }));
        return;
      case "scrolls":
        scrollsTo(move.to);
        drawsLate(session, 0);
        return happened({ kind: "stands", scrolledTo: scrolledTo() });
      case "scrolls_smoothly":
        return scrollTo(move.to, tokenNumber("--moves") === 0 ? "instant" : "smooth");
      case "draws":
        return drawsLate(session, move.owed);
      case "glides":
        return drawn.glides(move);
    }
  };
  const measures = () => {
    const rows = drawn.measured(scrolledTo() + page.owed);
    sizes.watch([session, ...session.children, ...[...rows.keys()].map((row) => partIn(row, "bubble") ?? row)]);
    happened({ kind: "measured", ...at(), ...measuredIn(session, rows) });
  };

  const sizesChanged = () => happened({ kind: "resized", ...at() });
  const sizes = sizesWatched(sizesChanged);
  const stopHearingHeight = whenVisibleHeightMoves(sizesChanged);
  const stopHearingScrolls = hearsScrolls(
    () => happened({ kind: "scrolled", ...at(), pageWords: wordsIn(session) }),
    happened,
  );
  measures();
  return {
    holds: (covered) => happened({ kind: "covered", covered }),
    goesToLatest: () => happened({ kind: "latest_tapped" }),
    stop: () => {
      stopWaiting();
      stopDrawing();
      sizes.stop();
      stopHearingHeight();
      stopHearingScrolls();
    },
  };
}

interface RowsDrawn {
  readonly measured: (from: number) => Rows;
  readonly glides: (glides: Extract<FollowingMove, { readonly kind: "glides" }>) => void;
}

function rowsDrawn(session: HTMLElement): RowsDrawn {
  let rows: Rows = new Map();
  let laid = laidFrom(0, rows);
  return {
    measured: (from) => {
      rows = rowsIn(session, from);
      return rows;
    },
    glides: ({ was, now, after: stood }) => {
      const isInvitation = ([row]: readonly [HTMLElement, unknown]) => isMarkedAs(row, "invitation");
      const before = stood === "the invitation" ? new Map([...laid.rows].filter(isInvitation)) : laid.rows;
      const change = { was: { ...laid, from: was, rows: before }, now: laidFrom(now, rows) };
      laid = change.now;
      glide(change);
    },
  };
}

function hearsScrolls(scrolled: () => void, happened: (happening: FollowingHappening) => void): () => void {
  const unheard = new AbortController();
  const how = { passive: true, signal: unheard.signal };
  const lifted = ({ touches }: TouchEvent) => happened({ kind: "lifted", isDown: touches.length > 0 });
  const touched = ({ target }: TouchEvent) => {
    happened({ kind: "touched" });
    const under: GlobalEventHandlers | null =
      target instanceof HTMLElement || target instanceof SVGElement ? target : null;
    under?.addEventListener("touchend", lifted, how);
    under?.addEventListener("touchcancel", lifted, how);
  };
  hear("scroll", scrolled, how);
  hear("touchstart", touched, how);
  for (const moved of ["touchmove", "wheel", "keydown"] as const) {
    hear(moved, () => happened({ kind: "hand_moved" }), how);
  }
  return () => unheard.abort();
}

const measuredIn = (session: HTMLElement, rows: Rows): Omit<Measured, "end"> => ({
  conversing: partIn(session, "conversation") !== null,
  rows: rowsStanding(rows),
  clock: tokenNumber("--safe-area-top"),
  wide: session.offsetWidth,
  pageWords: wordsIn(session),
});

function rowsStanding(rows: Rows): Standing["rows"] {
  return new Map([...rows].map(([row, span]) => [rowId(row), { ...span, words: span.top + wordsDown(row) }]));
}

function drawsLate(session: HTMLElement, owed: number): void {
  session.style.translate = owed === 0 ? "" : `0 ${-owed}px`;
}

function scrollsTo(to: number): void {
  if (Math.abs(to - scrolledTo()) >= 1) {
    scrollTo(to, "instant");
  }
}

function afterFrames(frames: number, then: () => void): () => void {
  let left = frames;
  const stop = clock.frames(() => {
    left -= 1;
    if (left === 0) {
      stop();
      then();
    }
  });
  return stop;
}

function onceStill(then: () => void): () => void {
  let stop = clock.after(STILL_FOR_SECONDS, () => {
    stop = afterFrames(1, then);
  });
  return () => stop();
}
