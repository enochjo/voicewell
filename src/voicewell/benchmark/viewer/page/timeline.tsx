// The timeline of what was said, shown and done inside, sliding under a red line at the moment.
import { type ReactNode, useEffect, useRef, useState } from "react";
import type { Block, ClipTimeline, Row, SpotBlock } from "./clip_shown";
import { BAD, CONTROL, HEADED_PANEL, INK } from "./looks";
import { FATE_LOOK, SaidWords, UNSETTLED, VoiceChip } from "./said";
import { clock } from "./session_clock";

// A drift flag's colour: only watched, so not the red of a mistake.
const DRIFT = "#e67e22";
// The timeline's key to its marks.
const TIMELINE_KEY = (
  <span
    style={{ display: "inline-flex", gap: 14, fontSize: 12, color: "#555", alignItems: "center", flexWrap: "wrap" }}
  >
    <span style={FATE_LOOK.deletion}>deletion</span>
    <span style={FATE_LOOK.substitution}>substitution</span>
    <span style={FATE_LOOK["speaker confusion"]}>speaker confusion</span>
    <span style={{ border: `2px solid ${BAD}`, borderRadius: 3, padding: "0 3px" }}>given to someone else's voice</span>
    <span style={{ color: BAD, fontWeight: 700 }}>late</span>
    <span
      style={{ background: hatched(UNSETTLED), border: `1px solid ${UNSETTLED}`, borderRadius: 3, padding: "0 3px" }}
    >
      voice not settled yet
    </span>
    <span style={{ borderLeft: `3px solid ${DRIFT}`, color: DRIFT, fontWeight: 700, paddingLeft: 3 }}>drift</span>
  </span>
);

// One of a spot's candidates, its chance beside it and the one shown marked, as a timeline block's tooltip lists it.
function candidateSaid({ word, chance, isShown }: SpotBlock["candidates"][number]): string {
  return `${word === null ? "nothing said here" : `“${word}”`} ${Math.round(chance * 100)}%${isShown ? " (shown)" : ""}`;
}

// Stripes of `colour`, for a voice not settled yet.
function hatched(colour: string): string {
  return `repeating-linear-gradient(45deg, #fff 0 4px, ${colour}44 4px 8px)`;
}

// The timeline's rows: each one's name and what it holds, its share of the height, and whether it is inside the app.
const ROWS = [
  { name: "Said", sub: "the Reference: who really spoke, and what became of each word", share: 0.26, colour: "#222" },
  {
    name: "On the phone",
    sub: "each line when it appeared, under the voice it was given",
    share: 0.22,
    colour: "#222",
  },
  { name: "Heard", sub: "inside: the words as the hearing model wrote them", share: 0.17, colour: "#2b7bd6" },
  { name: "Words", sub: "inside: each spot's word shown, “–” for nothing", share: 0.14, colour: "#2b7bd6" },
  {
    name: "Who said it",
    sub: "inside: the voice each turn's Local speaker joined; drift, a turn that sounded like another voice",
    share: 0.21,
    colour: "#8e44ad",
  },
] as const;
// The ruler's height, the gap between rows, a row's least height, in px; and how narrow a block is drawn as a plain
// bar, never words broken a letter a line. Guessed.
const RULER = 18;
const ROW_GAP = 10;
const LEAST_ROW = 48;
const BARE_BELOW = 46;

// The timeline at the Reference's second `now`. A block clicked asks to `select` it and go there, gliding to each new
// `picked`; a drag asks to `scrub`; the block `selected` is outlined.
export function Timeline({
  timeline,
  colourOf,
  now,
  playing,
  selected,
  select,
  scrub,
  picked,
}: {
  readonly timeline: ClipTimeline;
  readonly colourOf: (speaker: string | undefined) => string;
  readonly now: number;
  readonly playing: boolean;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
  readonly scrub: (at: number) => void;
  readonly picked: object | null;
}) {
  const [zoom, setZoom] = useState(FIRST_ZOOM);
  const pxPerSecond = ZOOMS[zoom] as number;
  const box = useRef<HTMLDivElement>(null);
  const size = useSize(box, { width: 900, height: 500 });
  const { view, dontGlide } = useGlide(now, playing, picked);
  const frame = timelineFrame(view, size.width, pxPerSecond);
  const { onPointerDown, dragged } = useDrag("x", () => {
    const from = now;
    return (moved) => {
      dontGlide();
      // Dragged right goes earlier, never before 0.
      scrub(Math.max(0, from - moved / pxPerSecond));
    };
  });
  const usable = size.height - RULER - ROW_GAP * ROWS.length;
  const heights = ROWS.map(({ share }) => Math.max(LEAST_ROW, Math.floor(usable * share)));
  const tops = heights.reduce<number[]>(
    (all, height, index) => [...all, (all[index] as number) + height + ROW_GAP],
    [RULER],
  );
  const drawn = <Kind extends Block>(
    row: number,
    { blocks, layers }: Row<Kind>,
    look: (block: Kind) => { readonly style: React.CSSProperties; readonly words: ReactNode; readonly title: string },
  ) =>
    blocks.filter(frame.seen).map((block) => {
      const height = (heights[row] as number) / layers;
      const width = Math.max(6, (block.to - block.from) * pxPerSecond - 3);
      const isSelected = selected === block.key;
      const { style, words, title } = look(block);
      return (
        <button
          type="button"
          key={block.key}
          title={title}
          // A click doesn't take focus, so the browser never scrolls the timeline to show the block.
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            if (!dragged.current) {
              select(block.key, block.goTo);
            }
          }}
          style={{
            position: "absolute",
            left: frame.x(block.from),
            width,
            top: (tops[row] as number) + block.layer * height,
            height: height - 4,
            boxSizing: "border-box",
            overflow: "hidden",
            textAlign: "left",
            display: "block",
            font: "inherit",
            fontSize: 13,
            lineHeight: "17px",
            padding: width < BARE_BELOW ? 0 : "3px 5px",
            borderRadius: 5,
            cursor: "pointer",
            whiteSpace: "normal",
            outline: isSelected ? `3px solid ${INK}` : undefined,
            outlineOffset: 1,
            zIndex: isSelected ? 3 : 1,
            ...style,
          }}
        >
          {width < BARE_BELOW ? null : words}
        </button>
      );
    });
  return (
    <section
      style={{
        ...HEADED_PANEL,
        flex: 1,
        minHeight: 0,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: "6px 8px",
          borderBottom: "1px solid #eee",
          flexWrap: "wrap",
        }}
      >
        <button
          type="button"
          title="Zoom out"
          onClick={() => setZoom(Math.max(0, zoom - 1))}
          style={{ ...CONTROL, height: 26 }}
        >
          −
        </button>
        <button
          type="button"
          title="Zoom in"
          onClick={() => setZoom(Math.min(ZOOMS.length - 1, zoom + 1))}
          style={{ ...CONTROL, height: 26 }}
        >
          +
        </button>
        <span style={{ fontSize: 12, color: "#666", width: 96 }}>{Math.round(frame.across)} s across</span>
        <span style={{ fontSize: 12, color: "#888" }}>Click anything to go there · drag to look around ·</span>
        {TIMELINE_KEY}
      </div>
      <div
        ref={box}
        onPointerDown={onPointerDown}
        style={{ position: "relative", flex: 1, minHeight: 0, overflow: "hidden", cursor: "grab", userSelect: "none" }}
      >
        {frame.marks.map((mark) => (
          <span
            key={mark}
            style={{
              position: "absolute",
              left: frame.x(mark),
              top: 0,
              bottom: 0,
              borderLeft: "1px solid #f0f0f0",
              fontSize: 10,
              color: "#999",
              paddingLeft: 2,
            }}
          >
            {clock(mark)}
          </span>
        ))}
        {/* Inside the app from here down. */}
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: (tops[2] as number) - ROW_GAP / 2,
            borderTop: "1px dashed #ccc",
          }}
        />
        {drawn(0, timeline.said, ({ speaker, words }) => ({
          style: { border: "none", borderLeft: `4px solid ${colourOf(speaker)}`, background: `${colourOf(speaker)}14` },
          words: (
            <>
              <b style={{ color: colourOf(speaker) }}>{speaker} </b>
              <SaidWords words={words} instead={false} />
            </>
          ),
          title: `${speaker} said this`,
        }))}
        {drawn(1, timeline.shown, ({ voice, speaker, words, givenToOther }) => ({
          style: { border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`, background: "#fff" },
          words: (
            <>
              <VoiceChip voice={voice} colour={colourOf(speaker)} />
              {words}
            </>
          ),
          title: "Shown on the phone",
        }))}
        {drawn(2, timeline.heard, ({ words }) => ({
          style: { border: "1px solid #2b7bd6", background: "#eaf2fc" },
          words: <>“{words}”</>,
          title: "What the hearing model wrote",
        }))}
        {drawn(3, timeline.words, ({ candidates }) => ({
          style: { border: "1px solid #2b7bd6", background: "#f5f9fe" },
          words: candidates[0]?.word ?? "–",
          title: `The word scorer's candidates here: ${candidates.map(candidateSaid).join(", ")}`,
        }))}
        {drawn(4, timeline.turnsGivenToVoices, ({ voice, speaker, unsettled, givenToOther }) => ({
          style: {
            border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`,
            background: unsettled ? hatched(colourOf(speaker)) : `${colourOf(speaker)}22`,
            color: unsettled ? "#555" : colourOf(speaker),
            fontWeight: 700,
          },
          words: voice,
          title: "Which voice this speech was given",
        }))}
        {timeline.driftFlags
          .filter((flag) => frame.seen({ from: flag.at, to: flag.at }))
          .map((flag) => (
            <button
              type="button"
              key={flag.key}
              title={`Drift flagged: this Local speaker's turn sounded more like ${flag.soundsLike} than its own voice. Only watched: nothing was moved.`}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (!dragged.current) {
                  select(flag.key, flag.at);
                }
              }}
              style={{
                position: "absolute",
                left: frame.x(flag.at) - 1,
                top: tops[4] as number,
                height: (heights[4] as number) - 4,
                padding: "0 0 0 3px",
                border: "none",
                borderLeft: `3px solid ${DRIFT}`,
                background: "transparent",
                color: DRIFT,
                font: "inherit",
                fontSize: 11,
                fontWeight: 700,
                textAlign: "left",
                whiteSpace: "nowrap",
                cursor: "pointer",
                outline: selected === flag.key ? `3px solid ${INK}` : undefined,
                zIndex: 2,
              }}
            >
              drift → {flag.soundsLike}
            </button>
          ))}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            bottom: 0,
            width: TIMELINE_LABELS,
            background: "#fff",
            borderRight: "1px solid #eee",
            zIndex: 5,
          }}
        >
          {ROWS.map((row, index) => (
            <div
              key={row.name}
              style={{
                position: "absolute",
                top: tops[index],
                left: 8,
                right: 6,
                fontSize: 13,
                fontWeight: 700,
                color: row.colour,
              }}
            >
              {row.name}
              <div style={{ fontWeight: 400, fontSize: 11, color: "#888", lineHeight: 1.3 }}>{row.sub}</div>
            </div>
          ))}
        </div>
        <div
          style={{
            position: "absolute",
            left: frame.x(now) - 1,
            top: 0,
            bottom: 0,
            width: 2,
            background: BAD,
            zIndex: 4,
            pointerEvents: "none",
          }}
        />
      </div>
    </section>
  );
}

// The timeline's row labels' width, in px; and its zooms, in px a second, the first about 20 s across a timeline
// beside the other columns on a 1800 px window. Guessed.
const TIMELINE_LABELS = 112;
const ZOOMS = [12, 20, 34, 55, 90, 150, 240] as const;
const FIRST_ZOOM = 2;

// The timeline `width` px wide at `pxPerSecond`, the Reference's second `view` under its middle red line:
// where each second is drawn, the seconds across, its ruler's marks, and whether a span shows right of the labels.
function timelineFrame(
  view: number,
  width: number,
  pxPerSecond: number,
): {
  readonly x: (at: number) => number;
  readonly across: number;
  readonly marks: readonly number[];
  readonly seen: (span: { readonly from: number; readonly to: number }) => boolean;
} {
  const middle = TIMELINE_LABELS + (width - TIMELINE_LABELS) / 2;
  const x = (at: number) => middle + (at - view) * pxPerSecond;
  const across = (width - TIMELINE_LABELS) / pxPerSecond;
  // A mark every few seconds, closer the nearer the zoom, so marks stay apart. Guessed.
  const step = pxPerSecond >= 90 ? 1 : pxPerSecond >= 34 ? 2 : pxPerSecond >= 20 ? 5 : 10;
  const marks: number[] = [];
  for (let mark = Math.max(0, Math.floor((view - across / 2) / step) * step); mark < view + across / 2 + step; ) {
    marks.push(mark);
    mark += step;
  }
  // A little past either edge, so a block sliding in is already drawn.
  const seen = ({ from, to }: { readonly from: number; readonly to: number }) =>
    x(to) > TIMELINE_LABELS - 20 && x(from) < width + 20;
  return { x, across, marks, seen };
}

// How long a glide takes, in milliseconds: long enough for the eye to follow, short enough not to wait for. Guessed.
const GLIDE_MS = 200;

// The second the timeline shows under its red line: `now`, or, just after a jump to a new `picked` while paused, a glide
// there from where it was; `dontGlide` makes the jump to the last picked no glide.
function useGlide(now: number, playing: boolean, picked: object | null): { view: number; dontGlide: () => void } {
  const glide = useRef<{ readonly from: number; readonly startedAt: number } | null>(null);
  const shownAt = useRef(now);
  const last = useRef({ now, picked });
  if (now !== last.current.now) {
    const glides = picked !== last.current.picked && !playing;
    glide.current = glides ? { from: shownAt.current, startedAt: performance.now() } : null;
    last.current = { now, picked };
  }
  const [, redraw] = useState(0);
  useEffect(() => {
    if (glide.current === null) {
      return;
    }
    const frame = requestAnimationFrame(() => redraw((count) => count + 1));
    return () => cancelAnimationFrame(frame);
  });
  shownAt.current = now;
  if (glide.current !== null) {
    const { from, startedAt } = glide.current;
    const share = Math.min(1, Math.max(0, (performance.now() - startedAt) / GLIDE_MS));
    shownAt.current = from + (now - from) * (1 - (1 - share) ** 3);
    if (share >= 1) {
      glide.current = null;
    }
  }
  return {
    view: shownAt.current,
    dontGlide: () => {
      last.current = { ...last.current, picked };
    },
  };
}

// The size of the element `box` holds, in px, kept as it changes; `first` until it is measured.
function useSize(
  box: { readonly current: HTMLElement | null },
  first: { readonly width: number; readonly height: number },
): { readonly width: number; readonly height: number } {
  const [size, setSize] = useState(first);
  useEffect(() => {
    const element = box.current as HTMLElement;
    const observer = new ResizeObserver(() => setSize({ width: element.clientWidth, height: element.clientHeight }));
    observer.observe(element);
    return () => observer.disconnect();
  }, [box]);
  return size;
}

// How far a press must move, in px, to be a drag rather than a click.
const DRAG_PAST = 4;

// Dragging a panel along `axis`: at the press, `begin` gives what each move does, by how far, in px, from the press;
// `dragged` says whether the press became a drag, so the click that ends one selects nothing.
function useDrag(
  axis: "x" | "y",
  begin: () => (moved: number) => void,
): { readonly onPointerDown: (down: React.PointerEvent) => void; readonly dragged: { readonly current: boolean } } {
  const dragged = useRef(false);
  const onPointerDown = (down: React.PointerEvent) => {
    const drag = begin();
    dragged.current = false;
    const move = (event: PointerEvent) => {
      const moved = axis === "x" ? event.clientX - down.clientX : event.clientY - down.clientY;
      if (!dragged.current && Math.abs(moved) <= DRAG_PAST) {
        return;
      }
      dragged.current = true;
      drag(moved);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", () => window.removeEventListener("pointermove", move), { once: true });
  };
  return { onPointerDown, dragged };
}
