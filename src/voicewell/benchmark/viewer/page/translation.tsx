// The Viewer's Translation view: a stretch played on its own clock, a reader's phone picked beneath it, and the Clause
// panel, the language grid: a column per language of the run, one row per Clause under a now line, in the frame both
// benchmarks share.
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AMBER,
  BAD,
  GOOD,
  INK,
  LeftColumn,
  MUTED,
  PANEL,
  Phone,
  PlayerBar,
  RULE,
  SELECTED,
  STILL,
  useDrag,
  useGlide,
  useOpenedErrorMovesTime,
  useSize,
  useSpaceBarToggles,
  type View,
  ViewerFrame,
} from "./frame";
import {
  clauseTrack,
  clock,
  languageGrid,
  playFrom,
  type ReadingCell,
  type ShownError,
  type Silent,
  type StretchShown,
  silentAt,
  stretchShown,
  TOOK_TO_APPEAR_GUIDES,
  ticks,
} from "./shown";
import type { ViewerStretch, ViewerTranslationRun } from "./viewer_file";

// A stretch of the Translation run `translation`, by its picker value `place`, in the same frame as Diarization: a reader's
// screen in the phone, picked beneath it when the stretch has several, played on the stretch's own clock, as there is
// no audio, and the language grid beside it; the Error opened moves time to when its Clause first showed.
export function TranslationViewer({
  place,
  stretch,
  translation,
  ...view
}: View & {
  readonly place: string;
  readonly stretch: ViewerStretch;
  readonly translation: ViewerTranslationRun;
}) {
  const { run, showing, error, open, choose } = view;
  const shown = useMemo(() => stretchShown(stretch, translation), [stretch, translation]);
  // The reader whose phone is shown, by its place among the stretch's readers.
  const [reader, setReader] = useState(0);
  // Set while time runs on, from the moment play was pressed.
  const [running, setRunning] = useState<Silent | null>(null);
  // The stretch's moment shown, in seconds.
  const [moment, setMoment] = useState(0);
  useEffect(() => {
    if (running === null) {
      return;
    }
    let frame = requestAnimationFrame(function follow() {
      const at = silentAt(running, performance.now());
      setMoment(Math.min(at, shown.end));
      if (at >= shown.end) {
        setRunning(null);
        return;
      }
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, [running, shown.end]);
  const seek = (at: number) => {
    setRunning(null);
    setMoment(Math.max(0, Math.min(shown.end, at)));
  };
  // Set by a click, so the Clause panel glides to where it goes rather than jump.
  const glideNext = useRef(false);
  const goTo = (at: number) => {
    glideNext.current = true;
    seek(at);
  };
  const toggle = () => setRunning(running === null ? playFrom(moment, shown.end, performance.now()) : null);
  useSpaceBarToggles(toggle);
  useOpenedErrorMovesTime(error, goTo);
  const screen = shown.screenAt(moment, reader);
  return (
    <ViewerFrame
      filter={view.filter}
      title={view.title}
      left={<LeftColumn run={run} showing={showing} error={error} open={open} choose={choose} more={[]} />}
      underPhone={READER_PICKER}
      phoneColumn={(width) => (
        <>
          <Phone width={width} screen={screen} />
          <div style={{ fontSize: 12, color: MUTED, textAlign: "center", height: READER_PICKER - 6 }}>
            {shown.readers.length > 1 ? (
              <select
                aria-label="Reader's phone"
                value={reader}
                onChange={(event) => setReader(Number(event.target.value))}
                style={{ font: "inherit" }}
              >
                {shown.readers.map((label, place) => (
                  <option key={label} value={place}>
                    {label}
                  </option>
                ))}
              </select>
            ) : (
              shown.readers[0]
            )}
          </div>
        </>
      )}
      main={
        <>
          <PlayerBar
            ticked={ticks(run, place, showing, shown.end)}
            error={error}
            open={open}
            player={{ moment, end: shown.end, playing: running !== null, toggle, seek }}
            before={null}
          />
          <ClausePanel
            columns={languageGrid(translation)}
            shown={shown}
            now={moment}
            playing={running !== null}
            scrub={seek}
            goTo={goTo}
            glideNext={glideNext}
            error={error}
          />
        </>
      }
    />
  );
}

// How a wait or a Quality estimate judged at a glance is coloured.
const JUDGED = { green: GOOD, amber: AMBER, red: BAD } as const;
// The room under the phone, in px, for the reader picker.
const READER_PICKER = 34;
// Each column of the language grid takes an even share, never narrower than a Clause's words can be read in.
const gridColumns = (count: number) => Array.from({ length: count }, () => "minmax(150px, 1fr)").join(" ");
const CLAUSE_CELL = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } as const;
// A Clause's row's height, in px, each the same, so the now line moves through them evenly; and the room left of the
// rows, in px, for the now line's time, so it never covers a Clause.
const CLAUSE_ROW = 46;
const NOW_GUTTER = 76;
// The "Took to appear" bar's width in a cell, in px.
const BAR = 44;

// The stretch's Clauses, one row each in the order said, across the language grid's `columns`, at its moment `now`
// under a red line fixed in the panel's middle: rows above it said, rows below not yet. The rows slide past the line as
// time runs on; dragging or scrolling them asks to `scrub`, and a row clicked asks to `goTo` when it was said, the rows
// gliding there.
function ClausePanel({
  columns,
  shown,
  now,
  playing,
  scrub,
  goTo,
  glideNext,
  error,
}: {
  readonly columns: readonly { readonly code: string; readonly heading: string }[];
  readonly shown: StretchShown;
  readonly now: number;
  readonly playing: boolean;
  readonly scrub: (at: number) => void;
  readonly goTo: (at: number) => void;
  readonly glideNext: { current: boolean };
  readonly error: ShownError | null;
}) {
  const { rows } = shown.rowsAt(now);
  const template = gridColumns(columns.length);
  const track = useMemo(() => clauseTrack(shown.saidAt, shown.end, CLAUSE_ROW), [shown]);
  const view = useGlide(now, playing, glideNext);
  const box = useRef<HTMLDivElement>(null);
  const { height } = useSize(box, { width: 900, height: 400 });
  // A row clicked stays selected only while the Error open when it was clicked is.
  const [picked, setPicked] = useState<{ readonly row: number; readonly error: ShownError | null } | null>(null);
  const selected = picked?.error === error ? picked.row : null;
  const { onPointerDown, dragged } = useDrag("y", () => {
    const from = track.y(now);
    // Dragging the rows up brings later ones to the line.
    return (moved) => {
      glideNext.current = false;
      scrub(track.at(from - moved));
    };
  });
  // A scroll moves time as a drag does; the browser is kept from scrolling the page too.
  const scrolled = useRef({ now, scrub });
  scrolled.current = { now, scrub };
  useEffect(() => {
    const element = box.current as HTMLDivElement;
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      glideNext.current = false;
      const by = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? event.deltaY * 16 : event.deltaY;
      scrolled.current.scrub(track.at(track.y(scrolled.current.now) + by));
    };
    element.addEventListener("wheel", wheel, { passive: false });
    return () => element.removeEventListener("wheel", wheel);
  }, [track, glideNext]);
  const middle = height / 2;
  const columnHeading = { fontSize: 11, color: STILL, textTransform: "uppercase", letterSpacing: 0.5 } as const;
  return (
    <section
      style={{
        ...PANEL,
        padding: 0,
        flex: 1,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 14,
          padding: "8px 14px",
          borderBottom: `1px solid ${RULE}`,
          fontSize: 12,
          color: MUTED,
          flexWrap: "wrap",
        }}
      >
        <span>
          One row per Clause, <b style={{ color: INK }}>bold</b> where it was said · click a row to go there · drag or
          scroll to move through the stretch
        </span>
        <span style={{ flex: 1 }} />
        <span>
          <b style={{ color: INK }}>Bar</b> how long a reading took to appear, dashed at 3 s and 5 s
        </span>
        <span>
          <b style={{ color: INK }}>Badge</b> its Quality estimate
        </span>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: template,
          gap: 14,
          padding: `7px 14px 7px ${NOW_GUTTER}px`,
          borderBottom: `1px solid ${RULE}`,
          background: "#fafbfc",
          flex: "none",
        }}
      >
        {columns.map(({ code, heading }) => (
          <span key={code} style={columnHeading}>
            {heading}
          </span>
        ))}
      </div>
      <div
        ref={box}
        onPointerDown={onPointerDown}
        style={{ position: "relative", flex: 1, minHeight: 0, overflow: "hidden", cursor: "grab", userSelect: "none" }}
      >
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 0,
            transform: `translateY(${middle - track.y(view)}px)`,
          }}
        >
          {rows.map((row, index) => (
            // Clauses repeat their words, and rows never move, so a row is known by its place.
            <button
              type="button"
              key={index}
              title="Go to when this was said"
              // A click doesn't take focus, so the browser never scrolls the panel to show the row.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (!dragged.current) {
                  setPicked({ row: index, error });
                  goTo(shown.saidAt[index] as number);
                }
              }}
              style={{
                display: "grid",
                gridTemplateColumns: template,
                gap: 14,
                alignItems: "center",
                width: "100%",
                height: CLAUSE_ROW,
                boxSizing: "border-box",
                padding: `0 14px 0 ${NOW_GUTTER}px`,
                border: "none",
                borderBottom: "1px solid #f0f1f4",
                background: selected === index ? SELECTED : "transparent",
                boxShadow: selected === index ? `inset 3px 0 0 ${INK}` : undefined,
                font: "inherit",
                fontSize: 13,
                color: INK,
                textAlign: "left",
                cursor: "pointer",
                opacity: row.said ? 1 : 0.38,
              }}
            >
              {row.cells.map((cell, column) =>
                column === row.column ? (
                  <span key={columns[column]?.code} style={{ ...CLAUSE_CELL, fontWeight: 650 }} title={row.words}>
                    <span style={{ display: "block", color: STILL, fontWeight: 400, fontSize: 11 }}>{row.at}</span>
                    {row.words}
                  </span>
                ) : cell === null ? (
                  <span key={columns[column]?.code} />
                ) : (
                  <Reading key={columns[column]?.code} cell={cell} />
                ),
              )}
            </button>
          ))}
        </div>
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: middle - 1,
            height: 2,
            background: JUDGED.red,
            zIndex: 4,
            pointerEvents: "none",
          }}
        >
          <span
            style={{
              position: "absolute",
              left: 6,
              top: -9,
              fontSize: 10,
              fontWeight: 700,
              color: "#fff",
              background: JUDGED.red,
              borderRadius: 8,
              padding: "1px 7px",
              fontVariantNumeric: "tabular-nums",
            }}
          >
            now {clock(now)}
          </span>
        </div>
      </div>
    </section>
  );
}

// What one reader saw of a Clause: its "Took to appear" bar, its wait and its Quality estimate over its reading, or a
// waiting mark while it is said but not yet on that reader's phone.
function Reading({ cell }: { readonly cell: ReadingCell }) {
  return (
    <span style={{ minWidth: 0 }}>
      <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11 }}>
        <span
          style={{ position: "relative", width: BAR, height: 8, flex: "none", overflow: "hidden" }}
          title={cell.bar.fades ? `${cell.wait.text}: off the end of the scale` : ""}
        >
          {TOOK_TO_APPEAR_GUIDES.map((guide) => (
            <span
              key={guide.seconds}
              style={{
                position: "absolute",
                left: `${guide.at}%`,
                top: 0,
                bottom: 0,
                borderLeft: "1px dashed #d8dce5",
              }}
            />
          ))}
          <span
            style={{
              position: "absolute",
              top: 1,
              left: 0,
              height: 6,
              width: `${cell.bar.width}%`,
              borderRadius: cell.bar.fades ? 0 : "0 3px 3px 0",
              background: cell.bar.fades
                ? `linear-gradient(90deg, ${JUDGED.red} 85%, ${JUDGED.red}33)`
                : JUDGED[cell.bar.colour],
            }}
          />
        </span>
        <span
          style={{
            whiteSpace: "nowrap",
            fontVariantNumeric: "tabular-nums",
            color: cell.wait.slow ? JUDGED.red : STILL,
            fontWeight: cell.wait.slow ? 700 : 400,
          }}
        >
          +{cell.wait.text}
        </span>
        <span
          title={`Quality estimate ${cell.drift.score}, lower is better`}
          style={{
            borderRadius: 10,
            padding: "0 7px",
            fontWeight: 600,
            color: JUDGED[cell.drift.colour],
            background: `${JUDGED[cell.drift.colour]}1f`,
            whiteSpace: "nowrap",
          }}
        >
          {cell.drift.words}
        </span>
      </span>
      <span style={{ ...CLAUSE_CELL, display: "block" }} title={cell.waiting ? undefined : cell.text}>
        {cell.waiting ? <span style={{ color: STILL, letterSpacing: 3 }}>• • •</span> : cell.text}
      </span>
    </span>
  );
}
