// The Viewer's frame, whichever the benchmark: the status filter and title row over the columns, the left column's
// accordion, the phone, the player bar and the handles between columns; and the pieces both benchmarks' panels move time
// with. Each benchmark's view fills the frame with its own panel.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { type Screen, SessionView } from "../../../../../phone_page/src/shown_elsewhere";
import {
  benchmarkTitle,
  type ColumnWidths,
  clock,
  errorsShown,
  firstView,
  type Glide,
  glideAt,
  heading,
  hop,
  lastAndThisRun,
  runLanguages,
  type ShownError,
  SQUARE_SIGN,
  type Status,
  sessionBar,
  shareOf,
  squareGoesTo,
  ticks,
  viewerColumns,
  wholeRun,
  worstEstimated,
} from "./shown";
import type { FirstSquare, SentToViewer, WholeRunMark } from "./viewer_file";

// The page's one palette, whichever the benchmark: ink, muted text and rules; good, so-so and bad, wherever something is
// judged; grey for what holds still; the red of the now line; and the yellow of what is selected.
export const INK = "#111827";
export const MUTED = "#6b7280";
export const RULE = "#e5e7eb";
export const GOOD = "#1a9b5b";
export const AMBER = "#e0a100";
export const BAD = "#d93b3b";
export const STILL = "#7a8194";
export const NOW = BAD;
export const SELECTED = "#fff3c4";

// Each status's colour and how the status filter counts it.
const STATUS_STYLE: Readonly<Record<Status, { readonly colour: string; readonly counted: string }>> = {
  new: { colour: BAD, counted: "new" },
  "still there": { colour: STILL, counted: "still there" },
  fixed: { colour: GOOD, counted: "fixed" },
  found: { colour: AMBER, counted: "found, with no last run" },
};
export const EVERY_STATUS: readonly Status[] = ["new", "still there", "fixed", "found"];

export const PANEL = {
  boxSizing: "border-box",
  overflowY: "auto",
  border: `1px solid ${RULE}`,
  borderRadius: "10px",
  padding: "0.6em",
  background: "#fff",
} as const;

// A small control's one look, as the timeline's zoom buttons have it.
export const CONTROL = {
  height: 32,
  boxSizing: "border-box",
  border: `1px solid ${RULE}`,
  borderRadius: "8px",
  background: "#fff",
  fontSize: "14px",
  padding: "0 10px",
  whiteSpace: "nowrap",
  display: "inline-flex",
  alignItems: "center",
  cursor: "pointer",
} as const;

// A moment of a Clip gone to from outside its view: the Clip, by its picker value, and the session's moment.
export interface Moment {
  readonly place: string;
  readonly at: number;
}

// What each benchmark's view is handed: the run, the statuses shown, the Error opened and asking to open one, asking to
// view a Clip by its picker value, the moment of a Clip last gone to and asking to go to one, such as a worst-estimated
// Clause's, and the status filter and title row that head its columns.
export interface View {
  readonly run: SentToViewer;
  readonly showing: ReadonlySet<Status>;
  readonly error: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly choose: (place: string) => void;
  readonly wentTo: Moment | null;
  readonly goTo: (moment: Moment) => void;
  readonly filter: ReactNode;
  readonly title: ReactNode;
}

// What the player bar is handed of a benchmark's clock: its moment and end, whether playing, and asking to play or pause,
// or move.
export interface Player {
  readonly moment: number;
  readonly end: number;
  readonly playing: boolean;
  readonly toggle: () => void;
  readonly seek: (at: number) => void;
}

// The title row's height, in px, and the gap under it.
const TITLE_ROW = 44;
const UNDER_TITLE = 10;

// The columns' height, in px: the window's, less the title row's, but never so short the phone can't be read.
function viewHeight(): number {
  return Math.max(660, window.innerHeight - 16) - TITLE_ROW - UNDER_TITLE;
}

// A handle's column, in px: room for its grip and to catch the pointer.
const HANDLE = 14;

// Either benchmark's columns under the status filter, `filter`, and the title row, `title`: the `left` column; the
// `phoneColumn`, drawn at the phone's width, kept `underPhone` px of room under it; the benchmark's `main` column, taking
// the rest; and on Diarization the current-time panel. A handle between each two resizes the one beside it, and a double-click
// sets it back.
export function ViewerFrame({
  filter,
  title,
  left,
  underPhone,
  phoneColumn,
  main,
  currentTime,
}: {
  readonly filter: ReactNode;
  readonly title: ReactNode;
  readonly left: ReactNode;
  readonly underPhone: number;
  readonly phoneColumn: (width: number) => ReactNode;
  readonly main: ReactNode;
  readonly currentTime?: ReactNode;
}) {
  const [height, setHeight] = useState(viewHeight);
  useEffect(() => {
    const resized = () => setHeight(viewHeight());
    window.addEventListener("resize", resized);
    return () => window.removeEventListener("resize", resized);
  }, []);
  const [dragged, setDragged] = useState<ColumnWidths<number | null>>({ errors: null, phone: null, currentTime: null });
  const widths = viewerColumns(dragged, height, underPhone);
  const resize = (column: keyof ColumnWidths<number>) => (width: number | null) =>
    setDragged((was) => ({ ...was, [column]: width }));
  const currentTimeColumns = currentTime === undefined ? "" : ` ${HANDLE}px ${widths.currentTime}px`;
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `${widths.errors}px ${HANDLE}px ${widths.phone}px ${HANDLE}px minmax(0, 1fr)${currentTimeColumns}`,
        gridTemplateRows: `${TITLE_ROW}px ${height}px`,
        rowGap: UNDER_TITLE,
        color: INK,
      }}
    >
      {filter}
      <div style={{ gridColumn: "3 / -1", minWidth: 0, paddingLeft: 4 }}>{title}</div>
      {left}
      <ResizeBar title="Drag to resize the left column" column="left" resize={resize("errors")} />
      <div style={{ display: "flex", flexDirection: "column", gap: 10, minHeight: 0 }}>{phoneColumn(widths.phone)}</div>
      <ResizeBar
        title="Drag to resize the phone (it keeps iPhone 14 Pro's shape)"
        column="left"
        resize={resize("phone")}
      />
      <section style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0, minHeight: 0 }}>{main}</section>
      {currentTime === undefined ? null : (
        <>
          <ResizeBar title="Drag to resize the current-time panel" column="right" resize={resize("currentTime")} />
          {currentTime}
        </>
      )}
    </div>
  );
}

// The run's verdict, a pill per status counting its Errors, each a filter of the Errors listed and marked.
export function StatusFilter({
  counts,
  showing,
  setShowing,
}: {
  readonly counts: Readonly<Record<Status, number>>;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  return (
    <div style={{ display: "flex", gap: 6, alignItems: "center", height: "100%" }}>
      {EVERY_STATUS.filter((status) => (status === "found") === counts.found > 0).map((status) => {
        const on = showing.has(status);
        const { colour } = STATUS_STYLE[status];
        return (
          <button
            key={status}
            type="button"
            aria-pressed={on}
            title={on ? `Hide the ${status} Errors` : `Show the ${status} Errors`}
            onClick={() => {
              const next = new Set(showing);
              if (!next.delete(status)) {
                next.add(status);
              }
              setShowing(next);
            }}
            style={{
              flex: status === "still there" ? 1.6 : 1,
              height: 30,
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
              padding: "0 8px",
              borderRadius: 8,
              border: `1px solid ${on ? `${colour}55` : RULE}`,
              background: on ? `${colour}14` : "#fff",
              color: on ? INK : "#9ca3af",
              font: "inherit",
              fontSize: 13,
              cursor: "pointer",
              whiteSpace: "nowrap",
              transition: "background 150ms, border-color 150ms, color 150ms",
            }}
          >
            <span style={{ width: 8, height: 8, borderRadius: 4, background: on ? colour : "#d1d5db" }} />
            <b style={{ fontVariantNumeric: "tabular-nums" }}>{counts[status]}</b>
            <span>{STATUS_STYLE[status].counted}</span>
          </button>
        );
      })}
    </div>
  );
}

// The title, saying the run's benchmark, with the run under it; the run's languages, said plainly or a chip for each Source
// language; and the picker of its Clips at the far end, under their Condition, `chosen` picked; picking asks to `choose`.
export function TitleRow({
  run,
  groups,
  chosen,
  choose,
}: {
  readonly run: SentToViewer;
  readonly groups: readonly Choices[];
  readonly chosen: string;
  readonly choose: (picked: string) => void;
}) {
  const languages = runLanguages(run);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 16, height: "100%", minWidth: 0 }}>
      <div style={{ minWidth: 0 }}>
        <h1 style={{ margin: 0, fontSize: 19, fontWeight: 700, color: INK, lineHeight: 1.15 }}>
          What went wrong <span style={{ color: MUTED, fontWeight: 500 }}>{benchmarkTitle(run)}</span>
        </h1>
        <div style={{ color: MUTED, fontSize: 12, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {heading(run)}
        </div>
      </div>
      <span style={{ flex: 1 }} />
      <span style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 12, color: MUTED }}>
        {languages.text}
        {languages.chips.map((chip) => (
          <span
            key={chip}
            style={{
              border: `1px solid ${RULE}`,
              borderRadius: 10,
              padding: "1px 8px",
              color: INK,
              background: "#fff",
            }}
          >
            {chip}
          </span>
        ))}
      </span>
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: MUTED }}>
        Clip
        <Dropdown label="Clip" groups={groups} chosen={chosen} choose={choose} />
      </span>
    </div>
  );
}

// A picker's choices under one heading, or under none.
interface Choices {
  readonly label: string | null;
  readonly choices: readonly { readonly value: string; readonly text: string }[];
}

// A drop-down of `groups`, `chosen` picked, drawn the page's one way. Picking asks to `choose`.
function Dropdown({
  groups,
  chosen,
  choose,
  label,
}: {
  readonly groups: readonly Choices[];
  readonly chosen: string;
  readonly choose: (picked: string) => void;
  readonly label?: string;
}) {
  const options = (choices: Choices["choices"]) =>
    choices.map(({ value, text }) => (
      <option key={value} value={value}>
        {text}
      </option>
    ));
  return (
    <select
      aria-label={label}
      value={chosen}
      onChange={(event) => choose(event.target.value)}
      style={{
        appearance: "none",
        height: 32,
        minWidth: 220,
        padding: "0 30px 0 12px",
        borderRadius: 8,
        border: `1px solid ${RULE}`,
        background: `#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%236b7280' stroke-width='1.5' fill='none'/%3E%3C/svg%3E") no-repeat right 11px center`,
        color: INK,
        font: "inherit",
        fontSize: 14,
        fontWeight: 600,
        cursor: "pointer",
      }}
    >
      {groups.map(({ label: heading, choices }) =>
        heading === null ? (
          options(choices)
        ) : (
          <optgroup key={heading} label={heading}>
            {options(choices)}
          </optgroup>
        ),
      )}
    </select>
  );
}

// Previous and Next around `children` in one frame, stepping through things named `noun`; an end with none to step to
// is greyed.
export function Stepper({
  noun,
  previous,
  next,
  children,
}: {
  readonly noun: string;
  readonly previous: (() => void) | null;
  readonly next: (() => void) | null;
  readonly children: ReactNode;
}) {
  const step = (way: "left" | "right", to: (() => void) | null) => (
    <button
      type="button"
      title={`${way === "left" ? "Previous" : "Next"} ${noun}`}
      disabled={to === null}
      onClick={() => to?.()}
      style={{
        width: 30,
        height: 30,
        flex: "none",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 0,
        border: "none",
        borderRadius: 7,
        background: "transparent",
        color: to === null ? "#d1d5db" : INK,
        cursor: to === null ? "default" : "pointer",
      }}
    >
      <Chevron way={way} />
    </button>
  );
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        border: `1px solid ${RULE}`,
        borderRadius: 8,
        height: 32,
        boxSizing: "border-box",
        background: "#fff",
        flex: "none",
      }}
    >
      {step("left", previous)}
      {children}
      {step("right", next)}
    </div>
  );
}

// An arrow of Previous and Next, drawn at one size.
function Chevron({ way }: { readonly way: "left" | "right" }) {
  return (
    <svg width="8" height="12" viewBox="0 0 8 12" aria-hidden="true">
      <path
        d={way === "left" ? "M6.5 1 1.5 6l5 5" : "M1.5 1l5 5-5 5"}
        stroke="currentColor"
        strokeWidth="1.8"
        fill="none"
      />
    </svg>
  );
}

// Play or Pause, round; the space bar does the same.
function PlayButton({ playing, toggle }: { readonly playing: boolean; readonly toggle: () => void }) {
  return (
    <button
      type="button"
      onClick={toggle}
      title={playing ? "Pause (space)" : "Play (space)"}
      aria-label={playing ? "Pause" : "Play"}
      style={{
        width: 34,
        height: 34,
        flex: "none",
        // A button's own padding would push the icon off the middle.
        padding: 0,
        borderRadius: "50%",
        border: "none",
        background: INK,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
      }}
    >
      <Icon shape={playing ? "pause" : "play"} colour="#fff" />
    </button>
  );
}

// Play and Pause drawn at one size, which text arrows aren't. Play's triangle sits a little right of the box's middle,
// so its weight looks centred.
function Icon({ shape, colour }: { readonly shape: "play" | "pause"; readonly colour: string }) {
  const drawn = { play: "M2.5 0 L10.5 6 L2.5 12 Z", pause: "M1.5 0 H4.5 V12 H1.5 Z M7.5 0 H10.5 V12 H7.5 Z" };
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" style={{ display: "block" }}>
      <path d={drawn[shape]} fill={colour} />
    </svg>
  );
}

type Tick = ReturnType<typeof ticks>[number];

// Play, the time, the scrubber and stepping through the Errors `ticked`, in one row, whichever the benchmark; `before`, on
// Diarization, hatches the scrubber before the Phone's tap.
export function PlayerBar({
  ticked,
  error,
  open,
  player,
  before,
}: {
  readonly ticked: readonly Tick[];
  readonly error: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly player: Player;
  readonly before: Before | null;
}) {
  const previous = hop(ticked, error, player.moment, -1);
  const next = hop(ticked, error, player.moment, 1);
  const place = ticked.findIndex((tick) => tick.error === error?.error);
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 14,
        flex: "none",
        height: 48,
        padding: "0 12px",
        border: `1px solid ${RULE}`,
        borderRadius: 10,
        background: "#fff",
      }}
    >
      <PlayButton playing={player.playing} toggle={player.toggle} />
      <span style={{ fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", fontSize: 13 }}>
        <b style={{ color: INK }}>{clock(player.moment)}</b>
        <span style={{ color: "#9ca3af" }}> / {clock(player.end)}</span>
      </span>
      <Scrubber
        now={player.moment}
        end={player.end}
        ticked={ticked}
        opened={error}
        open={open}
        seek={player.seek}
        before={before}
      />
      <Stepper
        noun="Error"
        previous={previous === undefined ? null : () => open(previous)}
        next={next === undefined ? null : () => open(next)}
      >
        <span
          style={{
            fontSize: 12,
            color: MUTED,
            padding: "0 4px",
            minWidth: 64,
            textAlign: "center",
            fontVariantNumeric: "tabular-nums",
            whiteSpace: "nowrap",
          }}
        >
          {place < 0 ? `${ticked.length} Errors` : `Error ${place + 1} of ${ticked.length}`}
        </span>
      </Stepper>
    </div>
  );
}

// The scrubber's track hatched before a Phone's tap: how far along the tap falls, and what the hatching says.
type Before = ReturnType<typeof sessionBar>;

// Where the scrubber's track runs, in px from its top.
const TRACK_Y = 26;

// The scrubber over the session to its `end` at its moment `now`: a thin track, hatched as `before` says, the
// Errors `ticked` as slim markers above it, the one `opened` marked. Dragging asks to `seek`; a marker hovered says its
// Error, and clicked asks to `open` it.
function Scrubber({
  now,
  end,
  ticked,
  opened,
  open,
  seek,
  before,
}: {
  readonly now: number;
  readonly end: number;
  readonly ticked: readonly Tick[];
  readonly opened: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly seek: (at: number) => void;
  readonly before: Before | null;
}) {
  const [hovered, setHovered] = useState<Tick | null>(null);
  const [dragging, setDragging] = useState(false);
  const [pointedAt, setPointedAt] = useState<number | null>(null);
  const share = shareOf(now, end);
  const { tapShare, silence } = before ?? { tapShare: 0, silence: null };
  const at = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    return Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * end;
  };
  return (
    <div
      role="slider"
      aria-label="Time"
      aria-valuemin={0}
      aria-valuemax={end}
      aria-valuenow={now}
      aria-valuetext={clock(now)}
      tabIndex={0}
      onKeyDown={(event) => {
        const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (by !== undefined) {
          event.preventDefault();
          seek(Math.max(0, Math.min(end, now + by)));
        }
      }}
      onPointerDown={(event) => {
        // A marker's own click opens its Error.
        if ((event.target as HTMLElement).closest("[data-tick]") !== null) {
          return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        setDragging(true);
        seek(at(event));
      }}
      onPointerMove={(event) => {
        if (dragging) {
          seek(at(event));
        }
        setPointedAt(at(event));
      }}
      onPointerUp={() => setDragging(false)}
      onPointerCancel={() => setDragging(false)}
      onPointerLeave={() => setPointedAt(null)}
      style={{
        position: "relative",
        flex: 1,
        minWidth: 120,
        height: 40,
        cursor: "pointer",
        outline: "none",
        touchAction: "none",
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: TRACK_Y - 2,
          height: 4,
          borderRadius: 2,
          background: RULE,
          overflow: "hidden",
        }}
      >
        <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${share}%`, background: INK }} />
        {silence === null ? null : (
          <div
            title={silence}
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              bottom: 0,
              width: `${tapShare}%`,
              background: "repeating-linear-gradient(45deg, #d1d5db 0 3px, #f3f4f6 3px 6px)",
            }}
          />
        )}
      </div>
      {ticked.map((tick) => {
        const isOpened = opened?.error === tick.error;
        const lit = isOpened || hovered === tick;
        const { colour } = STATUS_STYLE[tick.error.status];
        return (
          <button
            type="button"
            key={`${tick.error.kind} ${tick.error.status} ${tick.error.from_s}`}
            data-tick=""
            aria-label={`${tick.error.status} ${tick.error.kind} at ${clock(tick.at)}`}
            onPointerEnter={() => setHovered(tick)}
            onPointerLeave={() => setHovered(null)}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => open(tick)}
            style={{
              padding: 0,
              border: "none",
              background: "transparent",
              position: "absolute",
              left: `${tick.share}%`,
              top: 4,
              width: 9,
              height: 16,
              marginLeft: -4.5,
              cursor: "pointer",
              zIndex: lit ? 3 : 2,
            }}
          >
            <span
              style={{
                position: "absolute",
                left: lit ? 2.5 : 3.5,
                bottom: 0,
                width: lit ? 4 : 2,
                height: lit ? 16 : 11,
                borderRadius: 2,
                background: colour,
                boxShadow: isOpened ? `0 0 0 2px #fff, 0 0 0 3.5px ${colour}` : undefined,
                transition: "height 120ms, width 120ms",
              }}
            />
          </button>
        );
      })}
      <div
        style={{
          position: "absolute",
          left: `${share}%`,
          top: TRACK_Y,
          width: dragging ? 16 : 13,
          height: dragging ? 16 : 13,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background: "#fff",
          border: `2px solid ${INK}`,
          boxSizing: "border-box",
          boxShadow: "0 1px 3px #0003",
          pointerEvents: "none",
          zIndex: 4,
          transition: "width 100ms, height 100ms",
        }}
      />
      {pointedAt === null || hovered !== null ? null : (
        <span
          style={{
            position: "absolute",
            left: `${shareOf(pointedAt, end)}%`,
            top: TRACK_Y + 6,
            transform: "translateX(-50%)",
            fontSize: 10,
            color: MUTED,
            fontVariantNumeric: "tabular-nums",
            pointerEvents: "none",
          }}
        >
          {clock(pointedAt)}
        </span>
      )}
      {hovered === null ? null : (
        <div
          style={{
            position: "absolute",
            left: `${hovered.share}%`,
            bottom: "calc(100% + 2px)",
            transform: `translateX(${hovered.share > 75 ? "-92%" : hovered.share < 25 ? "-8%" : "-50%"})`,
            width: 260,
            padding: "8px 10px",
            borderRadius: 8,
            background: INK,
            color: "#fff",
            fontSize: 12,
            boxShadow: "0 8px 24px #0004",
            zIndex: 20,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              fontSize: 10,
              fontWeight: 700,
              letterSpacing: 0.5,
              // Still there's grey would vanish on the dark card.
              color: hovered.error.status === "still there" ? "#cbd5e1" : STATUS_STYLE[hovered.error.status].colour,
            }}
          >
            {hovered.error.status.toUpperCase()} · {hovered.error.kind.toUpperCase()} · {clock(hovered.at)}
          </div>
          <div style={{ marginTop: 3 }}>{hovered.text}</div>
          <div style={{ opacity: 0.55, marginTop: 4, fontSize: 11 }}>Click to open</div>
        </div>
      )}
    </div>
  );
}

// The second the timeline shows under its red line: `now`, or, just after a jump `glideNext` asked for while paused, a
// glide there from where it was.
export function useGlide(now: number, playing: boolean, glideNext: { current: boolean }): number {
  const glide = useRef<Glide | null>(null);
  const shownAt = useRef(now);
  const lastNow = useRef(now);
  if (now !== lastNow.current) {
    glide.current =
      glideNext.current && !playing ? { from: shownAt.current, to: now, startedAt: performance.now() } : null;
    glideNext.current = false;
    lastNow.current = now;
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
    const { at, done } = glideAt(glide.current, performance.now());
    shownAt.current = at;
    if (done) {
      glide.current = null;
    }
  }
  return shownAt.current;
}

// The left column as one accordion: each group of Errors, by kind, the whole run, then the benchmark's `more`, each under the same kind of header, one open at a time
// filling the column, the rest stacked as headers. An Error opened elsewhere opens its group and is scrolled to; the
// opened Error shows what the last run and this one showed in its place.
export function LeftColumn({
  run,
  showing,
  error,
  open,
  choose,
  goTo: goToMoment,
  more,
}: {
  readonly run: SentToViewer;
  readonly showing: ReadonlySet<Status>;
  readonly error: ShownError | null;
  readonly open: (error: ShownError) => void;
  readonly choose: (place: string) => void;
  readonly goTo: (moment: Moment) => void;
  readonly more: readonly Section[];
}) {
  const { groups } = errorsShown(run, showing);
  const whole = wholeRun(run);
  const first = firstView(run);
  const worst = worstEstimated(run);
  // The run's first view is open at first, unless the page opens on an Error.
  const [unfolded, setUnfolded] = useState<string | null>(() => error?.group ?? FIRST_VIEW);
  // A square or card goes to its Condition: its first Error, new first, or with none its first Clip.
  const goTo = (name: string) => {
    const goes = squareGoesTo(run, name);
    if (goes?.error != null) {
      open(goes.error);
    } else if (goes != null) {
      choose(goes.place);
    }
  };
  // Each Error opened, even one of a group shut by hand, opens its group.
  useEffect(() => {
    if (error !== null) {
      setUnfolded(error.group);
    }
  }, [error]);
  const chosen = useRef<HTMLButtonElement>(null);
  // The opened Error is scrolled to each time one is opened.
  useEffect(() => {
    const entry = chosen.current;
    const list = entry?.parentElement;
    if (entry == null || list == null) {
      return;
    }
    if (entry.offsetTop < list.scrollTop || entry.offsetTop + entry.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = entry.offsetTop - list.clientHeight / 4;
    }
  }, [error]);
  const quiet = (text: string) => <span style={{ color: MUTED, fontWeight: 400, fontSize: 12 }}>{text}</span>;
  const sections: readonly { key: string; title: string; aside: ReactNode; body: ReactNode }[] = [
    {
      key: FIRST_VIEW,
      title: first.verdict,
      aside: quiet("last run → this run"),
      body: <FirstView first={first} goTo={goTo} />,
    },
    {
      key: WORST_ESTIMATED,
      title: "Worst-estimated Clauses",
      aside: quiet("this run, worst first"),
      body: (
        <div style={{ padding: "6px 0" }}>
          {worst.map(({ condition, clauses }) => (
            <div key={condition} style={{ marginBottom: 6 }}>
              <div style={{ fontSize: 11, color: STILL, margin: "4px 10px" }}>{condition}</div>
              {clauses.length === 0 ? (
                <div style={{ fontSize: 12, color: MUTED, padding: "2px 10px" }}>No Clause estimated.</div>
              ) : null}
              {clauses.map((clause) => (
                <button
                  key={`${clause.place} ${clause.at} ${clause.text}`}
                  type="button"
                  onClick={() => goToMoment({ place: clause.place, at: clause.at })}
                  style={{
                    display: "block",
                    width: "100%",
                    textAlign: "left",
                    padding: "5px 10px",
                    border: "none",
                    borderBottom: "1px solid #eef0f3",
                    background: "transparent",
                    cursor: "pointer",
                    font: "inherit",
                    fontSize: 13,
                  }}
                >
                  <div style={{ display: "flex", gap: 8, fontSize: 11 }}>
                    <span style={{ color: MUTED }}>{clause.where}</span>
                    <span style={{ color: INK, fontWeight: 600, marginLeft: "auto" }}>{clause.estimate}</span>
                  </div>
                  <div>{clause.text}</div>
                </button>
              ))}
            </div>
          ))}
        </div>
      ),
    },
    {
      key: "Whole run",
      title: first.everyMetric,
      aside: quiet(whole.heading),
      body: (
        <div style={{ padding: "6px 10px" }}>
          {whole.groups.map(({ direction, row, marks }) => (
            <div key={`${direction ?? ""} ${row ?? ""}`} style={{ marginBottom: 6 }}>
              {direction === null && row === null ? null : (
                <div style={{ fontSize: 11, color: STILL, marginTop: 4 }}>
                  {[direction, row].filter((said) => said !== null).join(" · ")}
                </div>
              )}
              {marks.map((mark) => (
                <div
                  key={mark.name}
                  style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12, padding: "2px 0" }}
                >
                  <span>{mark.name}</span>
                  <Moved lastRun={mark.last_run} thisRun={mark.this_run} moved={mark.moved} />
                </div>
              ))}
            </div>
          ))}
        </div>
      ),
    },
    ...groups.map(({ title, newCount, errors }) => ({
      key: title,
      title,
      aside: (
        <>
          {newCount > 0 ? (
            <span
              style={{
                background: STATUS_STYLE.new.colour,
                color: "#fff",
                borderRadius: 10,
                padding: "1px 7px",
                fontSize: 12,
              }}
            >
              {newCount} new
            </span>
          ) : null}
          <span style={{ color: MUTED, fontWeight: 400 }}>{errors.length}</span>
        </>
      ),
      body: errors.map((shown) => {
        const isChosen = error?.error === shown.error;
        const { colour } = STATUS_STYLE[shown.error.status];
        return (
          <button
            key={`${shown.error.place} ${shown.error.status} ${shown.error.from_s}`}
            ref={isChosen ? chosen : undefined}
            type="button"
            onClick={() => open(shown)}
            style={{
              display: "block",
              width: "100%",
              textAlign: "left",
              padding: "7px 10px",
              border: "none",
              borderBottom: "1px solid #eef0f3",
              borderLeft: `4px solid ${isChosen ? colour : "transparent"}`,
              background: isChosen ? "#fffbea" : "transparent",
              cursor: "pointer",
              font: "inherit",
              fontSize: 13,
            }}
          >
            <div style={{ display: "flex", gap: 8, fontSize: 11 }}>
              <span style={{ color: colour, fontWeight: 700 }}>{shown.error.status.toUpperCase()}</span>
              <span style={{ color: MUTED }}>{shown.where}</span>
              {shown.group === shown.error.kind ? null : (
                <span style={{ color: INK, fontWeight: 600, marginLeft: "auto" }}>{shown.error.kind}</span>
              )}
            </div>
            <div style={{ opacity: shown.error.status === "fixed" ? 0.75 : 1 }}>{shown.text}</div>
            {isChosen
              ? lastAndThisRun(shown.error, run).map(([which, text]) => (
                  <div key={which} style={{ fontSize: 12, marginTop: 3 }}>
                    <span style={{ color: MUTED }}>{which}: </span>
                    {text}
                  </div>
                ))
              : null}
          </button>
        );
      }),
    })),
    ...more.map((section) => ({ ...section, aside: quiet(section.aside) })),
  ];
  return (
    <section
      style={{
        ...PANEL,
        padding: 0,
        height: "100%",
        overflow: "hidden",
        background: "#fafbfc",
        display: "flex",
        flexDirection: "column",
      }}
    >
      {groups.length === 0 ? <p style={{ color: MUTED, padding: "0.6em", margin: 0 }}>No Errors to show.</p> : null}
      {sections.map(({ key, title, aside, body }) => {
        const isOpen = unfolded === key;
        return (
          <div
            key={key}
            style={{
              // The open one takes all the room left, sliding as it changes; the rest keep only their header.
              flex: `${isOpen ? 1 : 0} 1 ${HEADER}px`,
              minHeight: HEADER,
              transition: "flex-grow 260ms ease",
              display: "flex",
              flexDirection: "column",
              borderBottom: `1px solid ${RULE}`,
            }}
          >
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setUnfolded(isOpen ? null : key)}
              style={{
                flex: "none",
                height: HEADER,
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "0 10px",
                border: "none",
                background: isOpen ? "#e9edf3" : "#f1f3f6",
                font: "inherit",
                fontSize: 14,
                fontWeight: 700,
                cursor: "pointer",
                textAlign: "left",
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  transition: "transform 200ms",
                  transform: isOpen ? "rotate(90deg)" : "none",
                }}
              >
                ▸
              </span>
              <span style={{ flex: 1 }}>{title}</span>
              {aside}
            </button>
            <div style={{ flex: 1, minHeight: 0, overflowY: "auto", position: "relative", background: "#fff" }}>
              {body}
            </div>
          </div>
        );
      })}
    </section>
  );
}

// The left column's first section's key: the run's first view; and the worst-estimated Clauses' section's.
const FIRST_VIEW = "First view";
const WORST_ESTIMATED = "Worst-estimated Clauses";

// A figure's move since the last run, as the run's comparison judged it; the figure alone with no last run.
function Moved({ lastRun, thisRun, moved }: { lastRun: string | null; thisRun: string; moved: WholeRunMark["moved"] }) {
  return (
    <span style={{ whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
      {lastRun !== null && <span style={{ color: STILL }}>{lastRun} → </span>}
      <b>{thisRun}</b> <span style={{ color: MOVED[moved].colour, fontSize: "0.85em" }}>{MOVED[moved].sign}</span>
    </span>
  );
}

// Each square's background in the grid, and its key's words.
const SQUARE: Readonly<Record<FirstSquare["moved"], { readonly background: string; readonly said: string }>> = {
  worse: { background: "#fbd5d5", said: "worse" },
  better: { background: "#d3f0e0", said: "better" },
  "about the same": { background: "#eceef2", said: "about the same" },
};

// The run's first view: the grid, always there and open at first but foldable; a card for each Condition that moved;
// and those about the same folded into one line. Its verdict is its section's title.
function FirstView({
  first,
  goTo,
}: {
  readonly first: ReturnType<typeof firstView>;
  readonly goTo: (name: string) => void;
}) {
  const [gridShut, setGridShut] = useState(false);
  const [steadyOpen, setSteadyOpen] = useState(false);
  const fold = (open: boolean, title: string, toggle: () => void) => (
    <button
      type="button"
      aria-expanded={open}
      onClick={toggle}
      style={{
        display: "flex",
        gap: 6,
        width: "100%",
        padding: "5px 0",
        border: "none",
        background: "none",
        font: "inherit",
        fontSize: 13,
        fontWeight: 600,
        cursor: "pointer",
        textAlign: "left",
      }}
    >
      <span>{open ? "▾" : "▸"}</span>
      <span>{title}</span>
    </button>
  );
  const square = (shown: ReturnType<typeof firstView>["rows"][number]["square"]) => (
    <td style={{ padding: 0 }}>
      <button
        type="button"
        title={`${shown.square.name}: ${SQUARE[shown.square.moved].said}`}
        onClick={() => goTo(shown.square.name)}
        style={{
          width: "100%",
          minWidth: 34,
          height: 28,
          border: "none",
          borderRadius: 4,
          background: SQUARE[shown.square.moved].background,
          font: "inherit",
          fontSize: 13,
          cursor: "pointer",
          color: shown.square.moved === "worse" ? BAD : shown.square.moved === "better" ? GOOD : INK,
        }}
      >
        {shown.sign}
      </button>
    </td>
  );
  return (
    <div style={{ padding: "6px 10px", fontSize: 13 }}>
      {fold(!gridShut, `Grid of every ${first.everyMetric.replace("Every Metric, every ", "")}`, () =>
        setGridShut(!gridShut),
      )}
      {gridShut ? null : (
        <>
          <table style={{ borderCollapse: "separate", borderSpacing: 3, fontSize: 12 }}>
            <tbody>
              {first.rows.map(({ name, square: shown }) => (
                <tr key={name}>
                  <th style={{ textAlign: "left", fontWeight: 600 }}>{name}</th>
                  {square(shown)}
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, fontSize: 11, color: MUTED, margin: "4px 0 8px" }}>
            {(Object.keys(SQUARE) as FirstSquare["moved"][]).map((moved) => (
              <span key={moved}>
                {SQUARE_SIGN[moved]} {SQUARE[moved].said}
              </span>
            ))}
            <span>small number: new Errors</span>
          </div>
        </>
      )}
      {first.cards.map((card) => (
        <div
          key={card.name}
          style={{
            border: `1px solid ${RULE}`,
            borderLeft: `4px solid ${card.moved === "worse" ? BAD : GOOD}`,
            borderRadius: 6,
            padding: "6px 8px",
            margin: "6px 0",
          }}
        >
          <div style={{ display: "flex", gap: 8, fontWeight: 700 }}>
            <span style={{ flex: 1 }}>{card.name}</span>
            {card.newErrors > 0 ? (
              <span style={{ background: BAD, color: "#fff", borderRadius: 10, padding: "1px 7px", fontSize: 12 }}>
                {card.newErrors} new Error{card.newErrors === 1 ? "" : "s"}
              </span>
            ) : null}
          </div>
          {card.lines.map((line) => (
            <div
              key={line.name}
              style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12, padding: "2px 0" }}
            >
              <span>{line.name}</span>
              <Moved lastRun={line.lastRun} thisRun={line.thisRun} moved={line.moved} />
            </div>
          ))}
          <button
            type="button"
            onClick={() => goTo(card.name)}
            style={{
              border: "none",
              background: "none",
              padding: 0,
              color: "#2563eb",
              font: "inherit",
              fontSize: 12,
              cursor: "pointer",
            }}
          >
            View it ▸
          </button>
        </div>
      ))}
      {first.steady === null ? null : (
        <>
          {fold(steadyOpen, first.steady.title, () => setSteadyOpen(!steadyOpen))}
          {steadyOpen
            ? first.steady.names.map((name) => (
                <div key={name} style={{ fontSize: 12, color: STILL, padding: "1px 0 1px 16px" }}>
                  {name}
                </div>
              ))
            : null}
        </>
      )}
    </div>
  );
}

// A section of the left column a benchmark adds: its key, title, the few words beside its title, and what it holds.
interface Section {
  readonly key: string;
  readonly title: string;
  readonly aside: string;
  readonly body: ReactNode;
}

// An accordion header's height, in px.
const HEADER = 38;

// The space bar asks to `toggle` play and pause, unless a drop-down or a player, which has its own, has the keyboard.
export function useSpaceBarToggles(toggle: () => void) {
  const toggled = useRef(toggle);
  toggled.current = toggle;
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.key !== " " || event.target instanceof HTMLSelectElement || event.target instanceof HTMLAudioElement) {
        return;
      }
      event.preventDefault();
      toggled.current();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);
}

// Each Error opened, `error`, asks to `moveTo` its moment, so the phone shows what it showed then.
export function useOpenedErrorMovesTime(error: ShownError | null, moveTo: (at: number) => void) {
  const moving = useRef(moveTo);
  moving.current = moveTo;
  useEffect(() => {
    if (error !== null) {
      moving.current(error.at);
    }
  }, [error]);
}

// The size of the element `box` holds, in px, kept as it changes; `first` until it is measured.
export function useSize(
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
export function useDrag(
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

// The real Phone page showing `screen`, in a phone `width` px wide in an iPhone 14 Pro's shape: frame, Dynamic Island,
// text and Bubbles all scale with its width, at 17px text, iOS's body size, when 393 wide, and the screen is clipped
// inside its frame. Only a session is drawn; any other screen leaves it blank.
export function Phone({ width, screen }: { readonly width: number; readonly screen: Screen }) {
  return (
    // Never grown or shrunk by what it shows or where it sits: a long transcript would otherwise stretch its frame.
    <div style={{ width, aspectRatio: "393 / 852", containerType: "inline-size", flex: "none", minHeight: 0 }}>
      <div
        style={{
          width: "100%",
          height: "100%",
          boxSizing: "border-box",
          border: "3cqw solid #111",
          borderRadius: "14cqw",
          // The Phone page's own background, the faint tint its white Bubbles sit on.
          background: "var(--page)",
          position: "relative",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          boxShadow: "0 8px 30px #0002",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: "2.4cqw",
            left: "50%",
            transform: "translateX(-50%)",
            width: "32cqw",
            height: "9.4cqw",
            background: "#111",
            borderRadius: "5cqw",
            zIndex: 1,
          }}
        />
        <div style={{ flex: 1, minHeight: 0, overflowY: "auto", padding: "15cqw 4cqw 6cqw", fontSize: "4.3cqw" }}>
          {screen.kind === "in_session" ? (
            <SessionView screen={screen} tapped={null} first={null} glides={false} />
          ) : null}
        </div>
      </div>
    </div>
  );
}

// A handle beside the column on its left or right, as `column` says, a short grip in the gap that a hovered or dragged handle shows as a line
// the column's height: dragging it asks to `resize` that column from its width as shown, and a double-click asks to
// resize it to null, its first width.
function ResizeBar({
  title,
  column,
  resize,
}: {
  readonly title: string;
  readonly column: "left" | "right";
  readonly resize: (width: number | null) => void;
}) {
  const [dragging, setDragging] = useState(false);
  const [hovered, setHovered] = useState(false);
  const grip = dragging ? "#64748b" : hovered ? "#94a3b8" : "#d1d5db";
  const line = dragging ? "#64748b" : "#cbd5e1";
  return (
    <hr
      title={`${title} · double-click to reset`}
      aria-orientation="vertical"
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onPointerDown={(down) => {
        down.preventDefault();
        const bar = down.currentTarget;
        const resized = column === "left" ? bar.previousElementSibling : bar.nextElementSibling;
        const start = resized?.getBoundingClientRect().width ?? 0;
        // A column right of the handle grows as the handle is dragged left.
        const sign = column === "left" ? 1 : -1;
        bar.setPointerCapture(down.pointerId);
        setDragging(true);
        const move = (event: PointerEvent) => resize(start + sign * (event.clientX - down.clientX));
        bar.addEventListener("pointermove", move);
        bar.addEventListener(
          "pointerup",
          () => {
            bar.removeEventListener("pointermove", move);
            setDragging(false);
          },
          { once: true },
        );
      }}
      onDoubleClick={() => resize(null)}
      style={{
        height: "100%",
        width: "100%",
        margin: 0,
        border: "none",
        cursor: "col-resize",
        touchAction: "none",
        // The grip, a short pill in the middle; and, hovered or dragged, a line the column's height behind it.
        background: [
          `url("data:image/svg+xml,${encodeURIComponent(
            `<svg xmlns='http://www.w3.org/2000/svg' width='10' height='40'><rect x='1' y='1' width='8' height='38' rx='4' fill='#fff'/><rect x='2' y='2' width='6' height='36' rx='3' fill='${grip}'/></svg>`,
          )}") center / 10px 40px no-repeat`,
          dragging || hovered ? `linear-gradient(${line}, ${line}) center / 2px 100% no-repeat` : "",
        ]
          .filter((layer) => layer !== "")
          .join(", "),
      }}
    />
  );
}

// How the run's figure moved since the last run, as its comparison judged it: the mark's colour and sign, and its words.
const MOVED: Readonly<Record<WholeRunMark["moved"], { colour: string; sign: string }>> = {
  better: { colour: GOOD, sign: "better" },
  worse: { colour: BAD, sign: "worse" },
  "about the same": { colour: STILL, sign: "≈ about the same" },
};
