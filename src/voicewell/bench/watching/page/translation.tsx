// Watching's Translation view: a stretch played on its own clock, the reader's phone, and the Clause panel, one row per
// Clause under a now line, in the frame both routes share.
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
  useOpenedFlagMovesTime,
  useSize,
  useSpaceBarToggles,
  type Watch,
  WatchingFrame,
} from "./frame";
import {
  clauseTrack,
  clock,
  playFrom,
  type ShownFlag,
  type Silent,
  type StretchShown,
  silentAt,
  stretchShown,
  TOOK_TO_APPEAR_GUIDES,
  ticks,
} from "./shown";
import type { WatchedStretch } from "./watching_file";

// A Translation stretch, by its picker value `place`, in the same frame as Hearing: the reader's screen in the phone,
// played on the stretch's own clock, as there is no audio, and the Clause panel beside it; the Flag opened moves time
// to when its Clause first showed.
export function TranslationWatching({
  place,
  stretch,
  ...watch
}: Watch & { readonly place: string; readonly stretch: WatchedStretch }) {
  const { run, showing, flag, open } = watch;
  const shown = useMemo(() => stretchShown(stretch), [stretch]);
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
  useOpenedFlagMovesTime(flag, goTo);
  const screen = shown.screenAt(moment);
  return (
    <WatchingFrame
      filter={watch.filter}
      title={watch.title}
      left={<LeftColumn run={run} showing={showing} flag={flag} open={open} more={[]} />}
      underPhone={0}
      phoneColumn={(width) => <Phone width={width} screen={screen} />}
      main={
        <>
          <PlayerBar
            ticked={ticks(run, place, showing, shown.end)}
            flag={flag}
            open={open}
            player={{ moment, end: shown.end, playing: running !== null, toggle, seek }}
            before={null}
          />
          <ClausePanel
            shown={shown}
            now={moment}
            playing={running !== null}
            scrub={seek}
            goTo={goTo}
            glideNext={glideNext}
            flag={flag}
          />
        </>
      }
    />
  );
}

// How a wait or a Meaning score judged at a glance is coloured.
const JUDGED = { green: GOOD, amber: AMBER, red: BAD } as const;
// The Clause panel's columns: English said, Took to appear, Lag, Korean on the phone, Meaning score.
const CLAUSE_COLUMNS = "minmax(110px, 1fr) minmax(120px, 1.5fr) 52px minmax(140px, 1.5fr) 92px";
const CLAUSE_CELL = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } as const;
// A Clause's row's height, in px, each the same, so the now line moves through them evenly; and the room left of the
// rows, in px, for the now line's time, so it never covers a Clause.
const CLAUSE_ROW = 36;
const NOW_GUTTER = 76;

// The stretch's Clauses, one row each in the order said, at its moment `now` under a red line fixed in the panel's
// middle: rows above it said, rows below not yet. The rows slide past the line as time runs on; dragging or scrolling
// them asks to `scrub`, and a row clicked asks to `goTo` when it was said, the rows gliding there.
function ClausePanel({
  shown,
  now,
  playing,
  scrub,
  goTo,
  glideNext,
  flag,
}: {
  readonly shown: StretchShown;
  readonly now: number;
  readonly playing: boolean;
  readonly scrub: (at: number) => void;
  readonly goTo: (at: number) => void;
  readonly glideNext: { current: boolean };
  readonly flag: ShownFlag | null;
}) {
  const { rows } = shown.rowsAt(now);
  const track = useMemo(() => clauseTrack(shown.saidAt, shown.end, CLAUSE_ROW), [shown]);
  const view = useGlide(now, playing, glideNext);
  const box = useRef<HTMLDivElement>(null);
  const { height } = useSize(box, { width: 900, height: 400 });
  // A row clicked stays selected only while the Flag open when it was clicked is.
  const [picked, setPicked] = useState<{ readonly row: number; readonly flag: ShownFlag | null } | null>(null);
  const selected = picked?.flag === flag ? picked.row : null;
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
        <span>Click a row to go there · drag or scroll to move through the stretch</span>
        <span style={{ flex: 1 }} />
        <span>
          <b style={{ color: INK }}>Bar</b> how long its Korean took to appear, dashed at 3 s and 5 s
        </span>
        <span>
          <b style={{ color: INK }}>Badge</b> its Meaning score
        </span>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: CLAUSE_COLUMNS,
          gap: 14,
          padding: `7px 14px 7px ${NOW_GUTTER}px`,
          borderBottom: `1px solid ${RULE}`,
          background: "#fafbfc",
          flex: "none",
        }}
      >
        <span style={columnHeading}>English said</span>
        <span style={columnHeading}>Took to appear</span>
        <span style={{ ...columnHeading, textAlign: "right" }}>Lag</span>
        <span style={columnHeading}>Korean on the phone</span>
        <span style={{ ...columnHeading, textAlign: "right" }}>Meaning score</span>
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
            // Clauses repeat their English, and rows never move, so a row is known by its place.
            <button
              type="button"
              key={index}
              title="Go to when this was said"
              // A click doesn't take focus, so the browser never scrolls the panel to show the row.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (!dragged.current) {
                  setPicked({ row: index, flag });
                  goTo(shown.saidAt[index] as number);
                }
              }}
              style={{
                display: "grid",
                gridTemplateColumns: CLAUSE_COLUMNS,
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
              <span style={CLAUSE_CELL} title={row.english}>
                {row.english}
              </span>
              <span
                style={{ position: "relative", height: 16, overflow: "hidden" }}
                title={row.bar.fades ? `${row.wait.text}: off the end of the scale` : ""}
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
                    top: 4,
                    left: 0,
                    height: 8,
                    width: `${row.bar.width}%`,
                    borderRadius: row.bar.fades ? 0 : "0 4px 4px 0",
                    background: row.bar.fades
                      ? `linear-gradient(90deg, ${JUDGED.red} 85%, ${JUDGED.red}33)`
                      : JUDGED[row.bar.colour],
                  }}
                />
              </span>
              <span
                style={{
                  textAlign: "right",
                  whiteSpace: "nowrap",
                  fontVariantNumeric: "tabular-nums",
                  fontSize: 12,
                  color: row.wait.slow ? JUDGED.red : STILL,
                  fontWeight: row.wait.slow ? 700 : 400,
                }}
              >
                {row.wait.text}
              </span>
              <span style={CLAUSE_CELL} title={row.waiting ? undefined : row.korean}>
                {row.waiting ? <span style={{ color: STILL, letterSpacing: 3 }}>• • •</span> : row.korean}
              </span>
              <span style={{ textAlign: "right" }} title={`Meaning score ${row.drift.score}, lower is better`}>
                <span
                  style={{
                    display: "inline-block",
                    borderRadius: 10,
                    padding: "1px 8px",
                    fontSize: 11,
                    fontWeight: 600,
                    color: JUDGED[row.drift.colour],
                    background: `${JUDGED[row.drift.colour]}1f`,
                    whiteSpace: "nowrap",
                  }}
                >
                  {row.drift.words}
                </span>
              </span>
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
