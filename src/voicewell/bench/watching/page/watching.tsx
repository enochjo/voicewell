// The Watching page: a whole run of either route, both its sides at once, in three columns under a title bar counting
// its Flags. The first lists the Flags; the second is the real Phone page's screen in an iPhone 14 Pro's shape, fed each message
// the Phone received at its moment in the after side; the third holds the opened Flag's card and plays a Hearing run's
// Recording, with its timeline of what was said, shown and went wrong, the Intestines folded, the scores and the Answer
// key, or a Translation stretch on its own clock, one row per Clause. Built apart from the Phone page, so it never ships
// with the Front desk.
import { Fragment, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import type { Screen } from "../../../../../phone_page/src/pure_piece";
import { SessionView } from "../../../../../phone_page/src/session_view";
import {
  answerKeyAt,
  barAt,
  type ClauseRow,
  type ClipShown,
  chipText,
  clipShown,
  clock,
  explanation,
  flagCard,
  flagsShown,
  happenedAround,
  heading,
  heardAt,
  hearingTimeline,
  hop,
  type LiveBar,
  layout,
  type Moment,
  menu,
  pickerPrompt,
  playFrom,
  recordingAt,
  routesPlayed,
  type ShownFlag,
  type Silent,
  type Status,
  scoresShown,
  sessionAt,
  sessionBar,
  shareOf,
  silentAt,
  stretchMenu,
  stretchShown,
  TIMELINE_LABELS,
  TOOK_TO_APPEAR_GUIDES,
  tickHovered,
  ticks,
  timelineView,
  timelineX,
  whoIsWho,
  wholeRun,
} from "./shown";
import type {
  ShownFigure,
  Watched,
  WatchedClip,
  WatchedPhone,
  WatchedStretch,
  WholeRunMark,
  WrongWord,
} from "./watching_file";

// Each status's colour and how the title bar counts it.
const STATUS_STYLE: Readonly<Record<Status, { readonly colour: string; readonly counted: string }>> = {
  new: { colour: "#d93b3b", counted: "new" },
  "still there": { colour: "#7a8194", counted: "still there" },
  fixed: { colour: "#1a9b5b", counted: "fixed" },
};
const EVERY_STATUS: readonly Status[] = ["new", "still there", "fixed"];

// The columns' one height, in px: the window's, less the title bar's, but never so short the phone can't be read.
function columnsHeight(): number {
  return Math.max(600, window.innerHeight - 140);
}

const PANEL = {
  boxSizing: "border-box",
  overflowY: "auto",
  border: "1px solid #ddd",
  borderRadius: "8px",
  padding: "0.6em",
} as const;

// Every control's one look, one height, so a row of them lines up.
const CONTROL = {
  height: 32,
  boxSizing: "border-box",
  border: "1px solid #d9d9de",
  borderRadius: "8px",
  background: "#fff",
  fontSize: "14px",
  padding: "0 10px",
  whiteSpace: "nowrap",
  display: "inline-flex",
  alignItems: "center",
  cursor: "pointer",
} as const;

// A cell of the row of play controls: one control tall, its contents centred on the row's line.
const ON_THE_LINE = { height: CONTROL.height, display: "flex", alignItems: "center" } as const;

function Page() {
  const [watched, setWatched] = useState<Watched | null>(null);
  // The Test clip or stretch watched, by its picker value.
  const [chosen, setChosen] = useState<string | null>(null);
  // The Flag opened, and the statuses the title bar's counts let through, every one at first.
  const [flag, setFlag] = useState<ShownFlag | null>(null);
  const [showing, setShowing] = useState<ReadonlySet<Status>>(new Set(EVERY_STATUS));
  // The kinds of Flag folded or unfolded by hand, kept while clips change.
  const turned = useState<ReadonlySet<string>>(new Set());
  // Opening a Flag watches where it is.
  const open = (opened: ShownFlag) => {
    setFlag(opened);
    setChosen(opened.flag.place);
  };
  // The run opens on the worst kind's first Flag, or, with none, its first Test clip or stretch.
  useEffect(() => {
    void fetch("/watched")
      .then((response) => response.json())
      .then((run: Watched) => {
        setWatched(run);
        const first = flagsShown(run, new Set(EVERY_STATUS)).groups[0]?.flags[0];
        if (first === undefined) {
          setChosen((run.route === "hearing" ? menu(run) : stretchMenu(run))[0]?.choices[0]?.value ?? null);
        } else {
          setFlag(first);
          setChosen(first.flag.place);
        }
      });
  }, []);
  const counts = watched === null ? null : flagsShown(watched, showing).counts;
  const flags =
    watched === null ? null : <FlagsList run={watched} showing={showing} turned={turned} opened={flag} open={open} />;
  // A run played one route, so only one of these holds anything.
  const clips = menu(watched);
  const stretches = stretchMenu(watched);
  const groups: readonly { readonly label: string; readonly choices: readonly { value: string; text: string }[] }[] =
    watched?.route === "translation" ? stretches : clips;
  const clip = clips.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const stretch = stretches.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  // Every Test clip or stretch the run played in one picker, under its situation or Test meeting.
  const picker = (
    <select
      aria-label={watched?.route === "translation" ? "Stretch" : "Clip"}
      style={{ ...CONTROL, width: 260 }}
      value={chosen ?? ""}
      onChange={(event) => {
        setFlag(null);
        setChosen(event.target.value);
      }}
    >
      <option value="" disabled>
        {watched === null ? "" : pickerPrompt(watched)}
      </option>
      {groups.map(({ label, choices }) => (
        <optgroup key={label} label={label}>
          {choices.map(({ value, text }) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
  return (
    <main style={{ fontFamily: "system-ui", display: "flex", flexDirection: "column", gap: 12 }}>
      {/* Which run, always in sight, so one is never taken for another. */}
      <header style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <div style={{ flex: "none" }}>
          <h1 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>What went wrong</h1>
          <div style={{ color: "#6b7280", fontSize: 12 }}>{watched === null ? "" : heading(watched)}</div>
        </div>
        <div style={{ flex: 1, display: "flex", justifyContent: "center", alignItems: "center", gap: 8 }}>
          {/* The run's verdict, each count also a filter of the Flags listed and ticked. */}
          {counts === null
            ? null
            : EVERY_STATUS.map((status) => {
                const on = showing.has(status);
                return (
                  <button
                    key={status}
                    type="button"
                    aria-pressed={on}
                    title={on ? `Hide the ${status} Flags` : `Show the ${status} Flags`}
                    onClick={() => {
                      const next = new Set(showing);
                      if (on) {
                        next.delete(status);
                      } else {
                        next.add(status);
                      }
                      setShowing(next);
                    }}
                    style={{
                      ...CONTROL,
                      borderRadius: 16,
                      fontWeight: 600,
                      color: on ? "#fff" : STATUS_STYLE[status].colour,
                      background: on ? STATUS_STYLE[status].colour : "#fff",
                      borderColor: STATUS_STYLE[status].colour,
                    }}
                  >
                    {counts[status]} {STATUS_STYLE[status].counted}
                  </button>
                );
              })}
          <span style={{ width: 1, height: 24, background: "#ddd", margin: "0 8px" }} />
          {picker}
        </div>
        {/* A run plays one route, so the switch holds only that one, chosen. */}
        <fieldset style={{ display: "flex", border: "none", margin: 0, padding: 0 }} aria-label="Route">
          {(watched === null ? [] : routesPlayed(watched)).map((route) => (
            <button
              key={route}
              type="button"
              aria-pressed="true"
              style={{ ...CONTROL, background: "#222", borderColor: "#222", color: "#fff", cursor: "default" }}
            >
              {route}
            </button>
          ))}
        </fieldset>
      </header>
      {watched !== null && clip !== undefined ? (
        <Watching
          key={clip.value}
          run={watched}
          watched={clip.watched}
          flags={flags}
          showing={showing}
          flag={flag}
          open={open}
        />
      ) : null}
      {watched !== null && stretch !== undefined ? (
        <TranslationWatching
          key={stretch.value}
          run={watched}
          place={stretch.value}
          stretch={stretch.watched}
          flags={flags}
          showing={showing}
          flag={flag}
          open={open}
        />
      ) : null}
    </main>
  );
}

function Watching({
  run,
  watched,
  flags,
  showing,
  flag,
  open,
}: {
  readonly run: Watched;
  readonly watched: WatchedClip;
  readonly flags: ReactNode;
  readonly showing: ReadonlySet<Status>;
  readonly flag: ShownFlag | null;
  readonly open: (flag: ShownFlag) => void;
}) {
  // Phone 1 first. One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const [chosen, setChosen] = useState(0);
  const phone = watched.phones[chosen] as WatchedPhone;
  const shown = useMemo(() => clipShown(watched), [watched]);
  const scores = useMemo(() => scoresShown(watched), [watched]);
  const audio = useRef<HTMLAudioElement>(null);
  // The Phone whose Recording the player holds, so its time is read on that Phone's clock; and whether the next
  // Recording is still loading, when the player's time is no Phone's.
  const loaded = useRef(phone);
  const loading = useRef(true);
  // The session's moment shown while the player can't give it: before the Phone's tap, or while a Recording loads. A
  // clip opens at the session's start.
  const held = useRef<number | null>(0);
  // Set while time runs on without the Recording, before the tap or while one loads, from the moment play was pressed.
  const silent = useRef<Silent | null>(null);
  const [playing, setPlaying] = useState(false);
  // The session's moment shown, in seconds.
  const [moment, setMoment] = useState(0);
  // At the Recording's end, the session's end, so the screen shows what arrived after it, such as the Voice names.
  const now = () => {
    const player = audio.current as HTMLAudioElement;
    return held.current ?? (player.ended ? shown.end : sessionAt(loaded.current, player.currentTime));
  };
  const isPlaying = () => silent.current !== null || !(audio.current as HTMLAudioElement).paused;
  const following = useRef({ now, isPlaying });
  following.current = { now, isPlaying };
  useEffect(() => {
    let frame = requestAnimationFrame(function follow() {
      const player = audio.current as HTMLAudioElement;
      const running = silent.current;
      if (running !== null) {
        const at = silentAt(running, performance.now());
        const second = heardAt(loaded.current, at, !loading.current);
        if (second === null) {
          held.current = at;
        } else {
          silent.current = null;
          held.current = null;
          player.currentTime = second;
          void player.play();
        }
      }
      setPlaying(following.current.isPlaying());
      setMoment(following.current.now());
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  const pause = () => {
    silent.current = null;
    (audio.current as HTMLAudioElement).pause();
  };
  // Time runs on from the moment shown, or from the start once at the end; the Recording takes over where it holds it.
  const play = () => {
    silent.current = playFrom(now(), shown.end, performance.now());
  };
  const toggle = () => (isPlaying() ? pause() : play());
  const toggled = useRef(toggle);
  toggled.current = toggle;
  // Paused at the session's moment `session`: its Recording's second, or, before its tap or while a Recording loads,
  // the moment held until played or moved.
  const seek = (session: number) => {
    pause();
    const second = heardAt(loaded.current, session, !loading.current);
    if (second === null) {
      held.current = session;
      return;
    }
    held.current = null;
    (audio.current as HTMLAudioElement).currentTime = second;
  };
  // Switching keeps the session's moment, and keeps playing if it was, in silence until the new Phone's Recording
  // loads and holds that moment.
  const choose = (next: number) => {
    const wasPlaying = isPlaying();
    const from = now();
    pause();
    loading.current = true;
    held.current = from;
    if (wasPlaying) {
      silent.current = { from, startedAt: performance.now() };
    }
    setChosen(next);
  };
  // A Recording just loaded holds the moment shown, unless that falls before its tap or time runs on in silence.
  const arrived = () => {
    loaded.current = phone;
    loading.current = false;
    const second = heardAt(phone, held.current as number, true);
    if (silent.current === null && second !== null) {
      held.current = null;
      (audio.current as HTMLAudioElement).currentTime = second;
    }
  };
  // The moment picked, explained in the Intestines, whose lanes stay folded until asked for.
  const [picked, setPicked] = useState<Moment | null>(null);
  const [inside, setInside] = useState(false);
  useSpaceBarToggles(toggled);
  // An opened Flag moves the slider to its moment, so the phone shows what it showed then.
  const seekTo = useRef(seek);
  seekTo.current = seek;
  useEffect(() => {
    if (flag !== null) {
      seekTo.current(flag.at);
    }
  }, [flag]);
  return (
    <Columns run={run} flags={flags} screen={shown.screenAt(chosen, moment)}>
      {flag === null ? null : <FlagCard flag={flag} route="hearing" />}
      {/* biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions. */}
      <audio
        ref={audio}
        src={`/recordings/${watched.name}/${phone.name}`}
        onLoadedMetadata={arrived}
        style={{ display: "none" }}
      />
      <div style={{ ...ON_THE_LINE, gap: "0.6em", flex: "none" }}>
        <button
          type="button"
          onClick={toggle}
          title={playing ? "Pause" : "Play"}
          style={{
            ...CONTROL,
            width: CONTROL.height,
            padding: 0,
            justifyContent: "center",
            borderRadius: "50%",
            background: "#222",
            borderColor: "#222",
          }}
        >
          <Icon shape={playing ? "pause" : "forward"} colour="#fff" />
        </button>
        <span style={{ fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", color: "#444" }}>
          {clock(moment)} / {clock(shown.end)}
        </span>
        <Slider
          now={moment}
          end={shown.end}
          ticked={ticks(run, watched.name, showing, shown.end)}
          opened={flag}
          open={open}
          seek={seek}
        >
          <BeforeTheTap phone={phone} now={moment} end={shown.end} />
        </Slider>
        <label style={{ display: "flex", gap: "0.4em", alignItems: "center", color: "#666" }}>
          Phone
          <select value={chosen} onChange={(event) => choose(Number(event.target.value))} style={CONTROL}>
            {watched.phones.map((each, number) => (
              <option key={each.name} value={number}>
                {each.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div
        style={{
          flex: 1,
          minHeight: 0,
          display: "grid",
          gridTemplateColumns: "minmax(0, 1fr) minmax(16em, 24em)",
          gap: "0.6em",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6em", minHeight: 0, overflowY: "auto" }}>
          <HearingTimeline watched={watched} now={moment} end={shown.end} seek={seek} />
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)", gap: "0.6em" }}>
            <HappenedAround {...happenedAround(watched, phone.name, moment)} />
            <WhoIsWho clip={watched} />
          </div>
          <button type="button" onClick={() => setInside(!inside)} style={{ ...CONTROL, alignSelf: "flex-start" }}>
            {inside ? "Hide" : "Show"} what happened inside ({watched.intestines.length} moments)
          </button>
          {inside && (
            <Intestines
              shown={shown}
              now={moment}
              phone={phone.name}
              picked={picked}
              pick={(each) => {
                setPicked(each);
                pause();
              }}
              seek={seek}
            />
          )}
          <EveryScore scores={scores} />
        </div>
        {/* On a short window the column scrolls rather than squeeze the Answer key out of sight. */}
        <div style={{ display: "flex", flexDirection: "column", minHeight: 0, overflowY: "auto" }}>
          <Headline scores={scores} />
          <AnswerKey {...answerKeyAt(watched, moment)} />
        </div>
      </div>
    </Columns>
  );
}

// The space bar plays and pauses, by `toggled`, unless a drop-down or a player, which has its own, has the keyboard.
function useSpaceBarToggles(toggled: { readonly current: () => void }) {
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
  }, [toggled]);
}

// The three columns under the title bar, whichever route: the Flags, over `run`'s whole run figures; the real Phone
// page showing `screen` in an iPhone 14 Pro's shape; and the route's own `children`; the first two each resized by the
// handle after it.
function Columns({
  run,
  flags,
  screen,
  children,
}: {
  readonly run: Watched;
  readonly flags: ReactNode;
  readonly screen: Screen;
  readonly children: ReactNode;
}) {
  // The Flags column's and the phone's widths as dragged by their handles, in px; null until dragged or once reset.
  const [flagsWidth, setFlagsWidth] = useState<number | null>(null);
  const [phoneWidth, setPhoneWidth] = useState<number | null>(null);
  const [height, setHeight] = useState(columnsHeight);
  useEffect(() => {
    const resized = () => setHeight(columnsHeight());
    window.addEventListener("resize", resized);
    return () => window.removeEventListener("resize", resized);
  }, []);
  const columns = layout(flagsWidth, phoneWidth, height);
  return (
    <div style={{ display: "grid", gridTemplateColumns: columns.columns, height, alignItems: "start" }}>
      {/* The run's Flags above; the whole run's figures below. */}
      <section style={{ ...PANEL, height, background: "#fafbfc", display: "flex", flexDirection: "column" }}>
        <div style={{ flex: 1, minHeight: 0, overflowY: "auto" }}>{flags}</div>
        <WholeRun run={run} />
      </section>
      <ResizeBar
        height={height}
        title="Drag to resize the Flags · double-click to reset"
        resize={setFlagsWidth}
        reset={() => setFlagsWidth(null)}
      />
      <Phone width={columns.phone.width}>
        {screen.kind === "in_session" ? <SessionView screen={screen} reducedMotion={false} /> : null}
      </Phone>
      <ResizeBar
        height={height}
        title="Drag to resize the phone (it keeps iPhone 14 Pro's shape) · double-click to reset"
        resize={setPhoneWidth}
        reset={() => setPhoneWidth(null)}
      />
      <section style={{ height, display: "flex", flexDirection: "column", gap: "0.8em", minWidth: 0 }}>
        {children}
      </section>
    </div>
  );
}

// The phone, `width` px wide in an iPhone 14 Pro's shape: frame, Dynamic Island, text and Bubbles all scale with its
// width, at 17px text, iOS's body size, when 393 wide, and the screen is clipped inside its frame.
function Phone({ width, children }: { readonly width: number; readonly children: ReactNode }) {
  return (
    <div style={{ width, aspectRatio: "393 / 852", containerType: "inline-size" }}>
      <div
        style={{
          width: "100%",
          height: "100%",
          boxSizing: "border-box",
          border: "3cqw solid #111",
          borderRadius: "14cqw",
          background: "#fff",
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
          {children}
        </div>
      </div>
    </div>
  );
}

type Tick = ReturnType<typeof ticks>[number];

// The slider over a session or stretch to its `end` at its moment `now`, the Flags `ticked` on it, the one `opened`
// marked, `children` drawn over its track: dragging asks to `seek`; a tick, clicked or hopped to, asks to `open` its Flag.
function Slider({
  now,
  end,
  ticked,
  opened,
  open,
  seek,
  children,
}: {
  readonly now: number;
  readonly end: number;
  readonly ticked: readonly Tick[];
  readonly opened: ShownFlag | null;
  readonly open: (flag: ShownFlag) => void;
  readonly seek: (at: number) => void;
  readonly children?: ReactNode;
}) {
  const [hovered, setHovered] = useState<Tick | null>(null);
  const [dragging, setDragging] = useState(false);
  const nowShare = shareOf(now, end);
  const pointed = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const pointer = { x: event.clientX - box.left, y: event.clientY - box.top - box.height / 2 };
    return {
      at: Math.max(0, Math.min(1, pointer.x / box.width)) * end,
      tick: tickHovered(ticked, pointer, box.width, nowShare),
    };
  };
  const previous = hop(ticked, opened, now, -1);
  const next = hop(ticked, opened, now, 1);
  return (
    <>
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
            seek(Math.max(0, Math.min(end, now + by)));
          }
        }}
        onPointerDown={(event) => {
          const { at, tick } = pointed(event);
          if (tick !== null) {
            open(tick);
            return;
          }
          event.currentTarget.setPointerCapture(event.pointerId);
          setDragging(true);
          setHovered(null);
          seek(at);
        }}
        onPointerMove={(event) => {
          const { at, tick } = pointed(event);
          if (dragging) {
            seek(at);
          } else {
            setHovered(tick);
          }
        }}
        onPointerUp={() => setDragging(false)}
        onPointerCancel={() => setDragging(false)}
        onPointerLeave={() => setHovered(null)}
        style={{
          flex: 1,
          minWidth: "4em",
          position: "relative",
          height: 40,
          touchAction: "none",
          outline: "none",
          cursor: hovered !== null ? "pointer" : dragging ? "grabbing" : "grab",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: "50%",
            left: 0,
            right: 0,
            height: "6px",
            marginTop: "-3px",
            borderRadius: "3px",
            background: `linear-gradient(to right, #555 ${nowShare}%, #d0d0d0 ${nowShare}%)`,
          }}
        />
        {children}
        {/* Thin, and longer than the handle is wide above and below it, so a tick beside the handle can still be hovered. */}
        {ticked.map((tick) => {
          const marked = opened?.flag === tick.flag || hovered === tick;
          return (
            <div
              key={`${tick.flag.kind} ${tick.flag.status} ${tick.flag.from_s}`}
              style={{
                position: "absolute",
                top: "50%",
                height: marked ? 40 : 32,
                marginTop: marked ? -20 : -16,
                left: `${tick.share}%`,
                width: marked ? 6 : 3,
                marginLeft: marked ? -3 : -1.5,
                borderRadius: 2,
                background: STATUS_STYLE[tick.flag.status].colour,
                boxShadow:
                  opened?.flag === tick.flag
                    ? `0 0 0 2px #fff, 0 0 0 4px ${STATUS_STYLE[tick.flag.status].colour}`
                    : marked
                      ? "0 0 0 2px #fff, 0 2px 6px #0004"
                      : undefined,
                zIndex: marked ? 2 : 1,
                pointerEvents: "none",
              }}
            />
          );
        })}
        <div
          style={{
            position: "absolute",
            top: "50%",
            left: `${nowShare}%`,
            width: dragging ? 22 : 18,
            height: dragging ? 22 : 18,
            boxSizing: "border-box",
            transform: "translate(-50%, -50%)",
            borderRadius: "50%",
            background: "#fff",
            border: "2px solid #222",
            boxShadow: "0 1px 4px #0003",
            zIndex: 3,
            opacity: hovered === null ? 1 : 0.35,
            pointerEvents: "none",
          }}
        />
        {hovered === null ? null : (
          <div
            style={{
              position: "absolute",
              left: `${hovered.share}%`,
              bottom: "calc(100% + 4px)",
              transform: `translateX(${hovered.share > 75 ? "-90%" : hovered.share < 25 ? "-10%" : "-50%"})`,
              width: 260,
              padding: "7px 10px",
              borderRadius: 8,
              background: "#222",
              color: "#fff",
              fontSize: 12,
              boxShadow: "0 6px 20px #0004",
              zIndex: 20,
              pointerEvents: "none",
            }}
          >
            <div style={{ fontSize: 10, fontWeight: 700, letterSpacing: 0.5 }}>
              {hovered.flag.status.toUpperCase()} · {hovered.flag.kind.toUpperCase()} · {clock(hovered.at)}
            </div>
            <div style={{ marginTop: 2 }}>{hovered.text}</div>
            <div style={{ opacity: 0.6, marginTop: 3 }}>Click to open</div>
          </div>
        )}
      </div>
      <button
        type="button"
        title="Previous Flag"
        disabled={previous === undefined}
        onClick={() => open(previous as Tick)}
        style={CONTROL}
      >
        <Icon shape="back" colour="#222" /> Flag
      </button>
      <button
        type="button"
        title="Next Flag"
        disabled={next === undefined}
        onClick={() => open(next as Tick)}
        style={CONTROL}
      >
        Flag <Icon shape="forward" colour="#222" />
      </button>
    </>
  );
}

// The stretch of a Hearing slider before `phone`'s tap, at the session's moment `now` of its `end`: striped, and said.
function BeforeTheTap({
  phone,
  now,
  end,
}: {
  readonly phone: WatchedPhone;
  readonly now: number;
  readonly end: number;
}) {
  const { tapShare, silence } = sessionBar(phone, now, end);
  if (silence === null) {
    return null;
  }
  return (
    <>
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: 0,
          width: `${tapShare}%`,
          height: "6px",
          marginTop: "-3px",
          borderRadius: "3px 0 0 3px",
          background: "repeating-linear-gradient(45deg, #d6d6d6 0 4px, #ececec 4px 8px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: `${tapShare}%`,
          top: "50%",
          height: "20px",
          marginTop: "-10px",
          width: "2px",
          background: "#888",
        }}
      />
      <span
        style={{
          position: "absolute",
          top: "calc(100% - 4px)",
          left: 0,
          fontSize: "0.7em",
          lineHeight: 1,
          color: "#777",
          whiteSpace: "nowrap",
        }}
      >
        {silence}
      </span>
    </>
  );
}

// The kinds of Flag folded or unfolded by hand, each the other way from how it starts, and setting them.
type Folds = readonly [ReadonlySet<string>, (turned: ReadonlySet<string>) => void];

// The run's Flags with a status `showing`, grouped by kind, the worst kind open at first, those `turned` the other way;
// clicking a Flag asks to `open` it, and the one `opened` is marked.
function FlagsList({
  run,
  showing,
  turned: [turned, setTurned],
  opened,
  open,
}: {
  readonly run: Watched;
  readonly showing: ReadonlySet<Status>;
  readonly turned: Folds;
  readonly opened: ShownFlag | null;
  readonly open: (flag: ShownFlag) => void;
}) {
  const { groups } = flagsShown(run, showing);
  return (
    <div>
      {groups.length === 0 ? <p style={{ color: "#6b7280", padding: "0.6em" }}>No Flags to show.</p> : null}
      {groups.map(({ kind, newCount, open: openAtFirst, flags }) => {
        const unfolded = openAtFirst !== turned.has(kind);
        return (
          <div key={kind}>
            <button
              type="button"
              aria-expanded={unfolded}
              onClick={() => {
                const next = new Set(turned);
                if (!next.delete(kind)) {
                  next.add(kind);
                }
                setTurned(next);
              }}
              style={{
                position: "sticky",
                top: 0,
                width: "100%",
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "8px 10px",
                border: "none",
                borderBottom: "1px solid #e5e7eb",
                background: "#f1f3f6",
                fontSize: 14,
                fontWeight: 700,
                cursor: "pointer",
                textAlign: "left",
              }}
            >
              <span>{unfolded ? "▾" : "▸"}</span>
              <span style={{ flex: 1 }}>{kind}</span>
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
              <span style={{ color: "#6b7280", fontWeight: 400 }}>{flags.length}</span>
            </button>
            {unfolded
              ? flags.map((shown) => {
                  const chosen = opened?.flag === shown.flag;
                  const { colour } = STATUS_STYLE[shown.flag.status];
                  return (
                    <button
                      key={`${shown.flag.place} ${shown.flag.status} ${shown.flag.from_s}`}
                      type="button"
                      onClick={() => open(shown)}
                      style={{
                        display: "block",
                        width: "100%",
                        textAlign: "left",
                        padding: "7px 10px",
                        border: "none",
                        borderBottom: "1px solid #eef0f3",
                        borderLeft: `4px solid ${chosen ? colour : "transparent"}`,
                        background: chosen ? "#fffbea" : "transparent",
                        cursor: "pointer",
                        fontSize: 13,
                      }}
                    >
                      <div style={{ display: "flex", gap: 8, fontSize: 11 }}>
                        <span style={{ color: colour, fontWeight: 700 }}>{shown.flag.status.toUpperCase()}</span>
                        <span style={{ color: "#6b7280" }}>{shown.where}</span>
                      </div>
                      <div
                        style={{
                          textDecoration: shown.flag.status === "fixed" ? "line-through" : undefined,
                          opacity: shown.flag.status === "fixed" ? 0.75 : 1,
                        }}
                      >
                        {shown.text}
                      </div>
                    </button>
                  );
                })
              : null}
          </div>
        );
      })}
    </div>
  );
}

// The opened Flag's card: its status and kind, where, and what was really said beside what each side showed; on
// Translation, its English and each side's Korean side by side.
function FlagCard({ flag, route }: { readonly flag: ShownFlag; readonly route: Watched["route"] }) {
  const { title, said, showed } = flagCard(flag.flag, route);
  const cells: readonly (readonly [string, string])[] = [
    [route === "hearing" ? "Really said" : "English", said],
    ...showed,
  ];
  return (
    <div
      style={{
        flex: "none",
        border: "1px solid #e5e7eb",
        borderLeft: `5px solid ${STATUS_STYLE[flag.flag.status].colour}`,
        borderRadius: 8,
        padding: "8px 12px",
        fontSize: 14,
        display: "grid",
        gridTemplateColumns: route === "hearing" ? "auto 1fr" : "repeat(3, minmax(0, 1fr))",
        gridAutoFlow: route === "hearing" ? "row" : "column",
        gridTemplateRows: route === "hearing" ? undefined : "auto auto auto",
        columnGap: 12,
        rowGap: 2,
      }}
    >
      <div style={{ gridColumn: "1 / -1", display: "flex", gap: 10, alignItems: "baseline" }}>
        <strong style={{ color: STATUS_STYLE[flag.flag.status].colour }}>{title}</strong>
        <span style={{ color: "#6b7280", fontSize: 12 }}>{flag.where}</span>
      </div>
      {cells.map(([side, text]) => (
        <Fragment key={side}>
          <span style={{ color: "#6b7280" }}>{side}</span>
          <span>{text}</span>
        </Fragment>
      ))}
    </div>
  );
}

// Play, Previous, Next and Pause drawn at one size, which text arrows aren't.
function Icon({ shape, colour }: { readonly shape: "forward" | "back" | "pause"; readonly colour: string }) {
  const drawn = {
    forward: "M2 0 L10 5 L2 10 Z",
    back: "M8 0 L0 5 L8 10 Z",
    pause: "M1 0 H4 V10 H1 Z M6 0 H9 V10 H6 Z",
  };
  return (
    <svg width="12" height="12" viewBox="0 0 10 10" aria-hidden="true">
      <path d={drawn[shape]} fill={colour} />
    </svg>
  );
}

// A handle `height` px tall after a column: dragging it asks to `resize` that column from its width as shown, and a
// double-click asks to `reset` it.
function ResizeBar({
  height,
  title,
  resize,
  reset,
}: {
  readonly height: number;
  readonly title: string;
  readonly resize: (width: number) => void;
  readonly reset: () => void;
}) {
  const [dragging, setDragging] = useState(false);
  return (
    <hr
      title={title}
      aria-orientation="vertical"
      onPointerDown={(down) => {
        down.preventDefault();
        const bar = down.currentTarget;
        const start = bar.previousElementSibling?.getBoundingClientRect().width ?? 0;
        bar.setPointerCapture(down.pointerId);
        setDragging(true);
        const move = (event: PointerEvent) => {
          const moved = event.clientX - down.clientX;
          resize(start + moved);
        };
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
      onDoubleClick={reset}
      style={{
        height,
        width: "100%",
        margin: 0,
        border: "none",
        cursor: "col-resize",
        borderRadius: "4px",
        background: "repeating-linear-gradient(#ccc 0 2px, transparent 2px 6px) center / 2px 100% no-repeat",
        backgroundColor: dragging ? "#dde8ff" : undefined,
        touchAction: "none",
      }}
    />
  );
}

// Each lane's colour; a Lane missing here fails the build.
const COLOURS: Readonly<Record<Moment["lane"], string>> = {
  Hearing: "#2b7bd6",
  "Who said it": "#8e44ad",
  Lines: "#1e9e5a",
  Translation: "#d68a00",
  "Sent to Phone": "#555",
};
// A Join's mark in Who said it: filled, so voices joined stand out from its other moments.
const JOINED = "#f3e8fa";
// The colour of the moment picked, unlike any lane's.
const PICKED = "#c2185b";
// Seconds shown either side of the red now-line at first; zoom keeps it within 1 and 30, about 2 to 60 shown.
const SHOWN_EITHER_SIDE = 8;
// A row's height, in ems, and the room above the first for the lane's name.
const ROW = 1.6;
const NAME_ROOM = 1.3;
// Each other Phone's thin line of grey ticks, and the gap below it, in px: tall enough to click.
const GREY_LINE = 6;
const GREY_GAP = 2;

// The middle panel: the clip's key moments in their lanes about a red now-line at `now`, other Phones' as grey ticks.
// A click picks a moment, explains it and pauses; zoom stretches time, dragging moves through it.
function Intestines({
  shown,
  now,
  phone,
  picked,
  pick,
  seek,
}: {
  readonly shown: ClipShown;
  readonly now: number;
  readonly phone: string;
  readonly picked: Moment | null;
  readonly pick: (moment: Moment) => void;
  readonly seek: (session: number) => void;
}) {
  const lanes = useMemo(() => shown.lanes(phone), [shown, phone]);
  const [shownEitherSide, setShownEitherSide] = useState(SHOWN_EITHER_SIDE);
  const zoom = (by: number) => setShownEitherSide((either) => Math.max(1, Math.min(30, either * by)));
  // Set by a drag, so the click that ends it picks nothing.
  const dragged = useRef(false);
  const lanesBox = useRef<HTMLDivElement>(null);
  // React's wheel listener can't stop the page scrolling, so the wheel is listened to directly.
  useEffect(() => {
    const box = lanesBox.current;
    if (box === null) {
      return;
    }
    // The wheel scrolls; only a pinch, which arrives as a wheel with Ctrl held, zooms.
    const wheel = (event: WheelEvent) => {
      if (!event.ctrlKey) {
        return;
      }
      event.preventDefault();
      zoom(event.deltaY > 0 ? 1.15 : 0.87);
    };
    box.addEventListener("wheel", wheel, { passive: false });
    return () => box.removeEventListener("wheel", wheel);
  }, []);
  const x = (time: number) => 50 + ((time - now) / shownEitherSide) * 50;
  return (
    <section style={{ ...PANEL, flex: 1, minHeight: "24em", display: "flex", flexDirection: "column", padding: 0 }}>
      <div style={{ display: "flex", gap: "0.4em", alignItems: "center", padding: "0.3em", fontSize: "0.8em" }}>
        <button type="button" title="Zoom in" onClick={() => zoom(0.5)} style={{ ...CONTROL, height: 26 }}>
          +
        </button>
        <button type="button" title="Zoom out" onClick={() => zoom(2)} style={{ ...CONTROL, height: 26 }}>
          −
        </button>
        <span>showing {Math.round(shownEitherSide * 2)} s</span>
      </div>
      <div
        ref={lanesBox}
        onPointerDown={(down) => {
          // A drag of more than 4px moves through time: a full width of drag is the seconds shown.
          const width = down.currentTarget.getBoundingClientRect().width;
          const from = now;
          dragged.current = false;
          const move = (event: PointerEvent) => {
            const moved = event.clientX - down.clientX;
            if (!dragged.current && Math.abs(moved) <= 4) {
              return;
            }
            dragged.current = true;
            seek(from - (moved / width) * 2 * shownEitherSide);
          };
          window.addEventListener("pointermove", move);
          window.addEventListener("pointerup", () => window.removeEventListener("pointermove", move), { once: true });
        }}
        style={{
          position: "relative",
          flex: 1,
          overflowY: "auto",
          overflowX: "hidden",
          cursor: "grab",
          userSelect: "none",
          touchAction: "pan-y",
        }}
      >
        {/* As tall as every lane, so the red line runs through them all when scrolled. */}
        <div style={{ position: "relative", minHeight: "100%" }}>
          <div
            style={{ position: "absolute", top: 0, bottom: 0, left: "50%", width: "2px", background: "red", zIndex: 3 }}
          />
          {lanes.map(({ lane, chips, bars, barRows, chipRows, others, greyLines }) => {
            const colour = COLOURS[lane];
            return (
              <div
                key={lane}
                style={{
                  position: "relative",
                  // A Hearing run is read as heard, so has nothing to translate: its Translation lane is one thin row.
                  height:
                    lane === "Translation"
                      ? `${NAME_ROOM}em`
                      : `calc(${NAME_ROOM + 0.2}em + max(${ROW}em, ${(barRows + chipRows) * ROW}em + ${greyLines.length * (GREY_LINE + GREY_GAP)}px))`,
                  borderBottom: "1px solid #eee",
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    left: "0.3em",
                    top: "0.2em",
                    fontSize: "0.75em",
                    fontWeight: 600,
                    color: colour,
                  }}
                >
                  {lane}
                  {lane === "Translation" && " · nothing to translate: a Hearing run is read as heard"}
                </span>
                {bars.map(({ bar, row }, index) => {
                  const left = x(bar.start);
                  const right = x(bar.end);
                  if (right < -5 || left > 105) {
                    return null;
                  }
                  // Darker up to the now-line, pale after; its words and a click's explanation are the message sent by now.
                  const { done, shownNow, label } = barAt(lane, bar, now);
                  const isPicked = picked !== null && bar.sends.includes(picked);
                  return (
                    <button
                      type="button"
                      key={`bar ${bar.start} ${index}`}
                      onClick={() => {
                        if (dragged.current) {
                          return;
                        }
                        pick(shownNow);
                      }}
                      style={{
                        position: "absolute",
                        left: `${left}%`,
                        width: `${right - left}%`,
                        top: `${NAME_ROOM + row * ROW}em`,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                        textAlign: "left",
                        font: "inherit",
                        fontSize: "0.72em",
                        padding: "0.1em 0.3em",
                        borderRadius: "4px",
                        border: `1px solid ${isPicked ? PICKED : colour}`,
                        background: isPicked ? PICKED : `linear-gradient(90deg, #ccc ${done}%, #f5f5f5 ${done}%)`,
                        color: isPicked ? "#fff" : "#000",
                        cursor: "pointer",
                        zIndex: isPicked ? 4 : undefined,
                      }}
                    >
                      {label}
                    </button>
                  );
                })}
                {chips.map(({ moment, row, next, joined }, index) => {
                  const left = x(moment.at);
                  if (left < -30 || left > 110) {
                    return null;
                  }
                  const isPicked = moment === picked;
                  return (
                    <button
                      type="button"
                      key={`${moment.at} ${index}`}
                      onClick={() => {
                        if (dragged.current) {
                          return;
                        }
                        pick(moment);
                      }}
                      style={{
                        position: "absolute",
                        left: `${left}%`,
                        top: `${NAME_ROOM + (barRows + row) * ROW}em`,
                        // Shortens its words rather than overlap the next moment in its row, but never out of sight, so
                        // every moment a step lands on can be seen and clicked.
                        maxWidth: next === undefined ? "14em" : `max(1em, min(14em, calc(${x(next) - left}% - 6px)))`,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                        font: "inherit",
                        fontSize: "0.72em",
                        padding: "0.1em 0.3em",
                        borderRadius: "4px",
                        border: `1px solid ${isPicked ? PICKED : colour}`,
                        background: isPicked ? PICKED : joined ? JOINED : "#fff",
                        color: isPicked ? "#fff" : "#000",
                        opacity: isPicked ? 1 : moment.at > now ? 0.5 : 1,
                        cursor: "pointer",
                        zIndex: isPicked ? 4 : undefined,
                      }}
                    >
                      {chipText(moment)}
                    </button>
                  );
                })}
                {/* Other Phones' moments and bars: thin grey marks on their Phone's line, no words, a click still explaining one. */}
                {others.map((other: LiveBar, index) => {
                  const left = x(other.start);
                  const right = x(other.end);
                  if (right < -5 || left > 105) {
                    return null;
                  }
                  const { shownNow } = barAt(lane, other, now);
                  const isPicked = picked !== null && other.sends.includes(picked);
                  return (
                    <button
                      type="button"
                      key={`other ${other.start} ${index}`}
                      aria-label={chipText(shownNow)}
                      title={chipText(shownNow)}
                      onClick={() => {
                        if (dragged.current) {
                          return;
                        }
                        pick(shownNow);
                      }}
                      style={{
                        position: "absolute",
                        left: `${left}%`,
                        width: `max(3px, ${right - left}%)`,
                        top: `calc(${NAME_ROOM + (barRows + chipRows) * ROW + 0.1}em + ${greyLines.indexOf(other.phone) * (GREY_LINE + GREY_GAP)}px)`,
                        height: `${GREY_LINE}px`,
                        padding: 0,
                        border: "none",
                        borderRadius: "2px",
                        background: isPicked ? PICKED : "#bbb",
                        // Faded for the future, as chips are.
                        opacity: isPicked ? 1 : other.start > now ? 0.25 : 0.6,
                        cursor: "pointer",
                        zIndex: isPicked ? 4 : undefined,
                      }}
                    />
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>
      <p
        style={{ margin: 0, padding: "0.5em", background: "#222", color: "#fff", fontSize: "0.85em", minHeight: "3em" }}
      >
        {explanation(picked, now)}
      </p>
    </section>
  );
}

// Each kind of word said wrong, by its band's colour in the Went wrong row.
const WENT_WRONG: Readonly<Record<WrongWord["kind"], string>> = {
  missed: "#f4a3a3",
  misheard: "#d93b3b",
  "wrong person": "#e0a100",
};
// A Delay within First shown's limit, and one past it.
const DELAY = { within: "#1a9b5b", slow: "#d93b3b" } as const;
// Each speaker's colour in the Really said row, in the order the Answer key first names them.
const SPEAKERS = ["#2b7bd6", "#8e44ad", "#1e9e5a", "#d68a00", "#c2185b", "#555"];
// A timeline row's height, in px.
const TIMELINE_ROW = 28;

// The Hearing timeline: the clip's Answer key, each line's Delay, what the Phone showed and what went wrong, on the
// first Phone's Recording, its labels kept at its left and its red playhead, at the session's moment `now`, kept in the
// middle as it plays or is dragged; a band clicked moves there.
function HearingTimeline({
  watched,
  now,
  end,
  seek,
}: {
  readonly watched: WatchedClip;
  readonly now: number;
  readonly end: number;
  readonly seek: (session: number) => void;
}) {
  const rows = useMemo(() => hearingTimeline(watched), [watched]);
  const first = watched.phones[0] as WatchedPhone;
  const box = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(600);
  useEffect(() => {
    const scroller = box.current as HTMLDivElement;
    const resized = new ResizeObserver(() => setVisible(scroller.clientWidth));
    resized.observe(scroller);
    return () => resized.disconnect();
  }, []);
  const view = timelineView(recordingAt(first, now), recordingAt(first, end), visible);
  useEffect(() => {
    (box.current as HTMLDivElement).scrollLeft = view.scroll;
  }, [view.scroll]);
  const speakers = [...new Set(rows.reallySaid.map((turn) => turn.speaker))];
  const block = (start: number, finish: number, row: number) =>
    ({
      position: "absolute",
      left: timelineX(start),
      width: Math.max(3, timelineX(finish) - timelineX(start)),
      top: row * TIMELINE_ROW + 4,
      height: TIMELINE_ROW - 8,
      boxSizing: "border-box",
      overflow: "hidden",
      whiteSpace: "nowrap",
      textOverflow: "ellipsis",
      fontSize: "0.72em",
      lineHeight: `${TIMELINE_ROW - 10}px`,
      padding: "0 0.3em",
      borderRadius: "4px",
    }) as const;
  return (
    <section style={{ ...PANEL, padding: 0, flex: "none" }}>
      <div ref={box} style={{ overflowX: "auto", overflowY: "hidden" }}>
        <div style={{ position: "relative", width: view.width, height: 4 * TIMELINE_ROW }}>
          {["Really said", "Delay", "Phone showed", "Went wrong"].map((label) => (
            <div
              key={label}
              style={{
                position: "sticky",
                left: 0,
                top: 0,
                width: TIMELINE_LABELS - 12,
                height: TIMELINE_ROW,
                lineHeight: `${TIMELINE_ROW}px`,
                fontSize: "0.75em",
                fontWeight: 600,
                color: "#444",
                background: "#fff",
                borderRight: "1px solid #eee",
                paddingLeft: "0.5em",
                boxSizing: "border-box",
                zIndex: 2,
              }}
            >
              {label}
            </div>
          ))}
          {rows.reallySaid.map((turn) => {
            const colour = SPEAKERS[speakers.indexOf(turn.speaker) % SPEAKERS.length];
            return (
              <div
                key={`said ${turn.start}`}
                title={`${turn.speaker}: ${turn.words}`}
                style={{
                  ...block(turn.start, turn.end, 0),
                  background: `${colour}22`,
                  borderLeft: `3px solid ${colour}`,
                }}
              >
                {turn.speaker}: {turn.words}
              </div>
            );
          })}
          {rows.delay.map((line) => {
            const colour = line.slow ? DELAY.slow : DELAY.within;
            return (
              <div
                key={`delay ${line.start}`}
                title={`${line.text} from said to first shown${line.slow ? ", past First shown's limit" : ""}`}
                style={{ ...block(line.start, line.end, 1), borderBottom: `2px solid ${colour}`, color: colour }}
              >
                {line.text} →
              </div>
            );
          })}
          {rows.phoneShowed.map((line) => (
            <div
              key={`shown ${line.start} ${line.words}`}
              title={`${line.voice}: ${line.words}`}
              style={{ ...block(line.start, line.end, 2), border: "1px solid #777" }}
            >
              {line.voice}: {line.words}
            </div>
          ))}
          {rows.wentWrong.map((word) => (
            <button
              type="button"
              key={`wrong ${word.start} ${word.kind}`}
              title={word.text}
              onClick={() => seek(sessionAt(first, word.start))}
              style={{
                ...block(word.start, word.end, 3),
                font: "inherit",
                fontSize: "0.72em",
                border: "none",
                background: WENT_WRONG[word.kind],
                color: word.kind === "misheard" ? "#fff" : "#000",
                cursor: "pointer",
              }}
            >
              {word.text}
            </button>
          ))}
          <div
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              left: view.playhead,
              width: 2,
              background: "red",
              zIndex: 1,
            }}
          />
        </div>
      </div>
    </section>
  );
}

// The dark box under the timeline: the Intestines' moments nearest the playhead, each when and what it was.
function HappenedAround({ heading, moments }: ReturnType<typeof happenedAround>) {
  return (
    <section style={{ ...PANEL, background: "#222", color: "#fff", border: "none", fontSize: "0.85em" }}>
      <h3 style={{ margin: "0 0 0.4em", fontSize: "1em" }}>{heading}</h3>
      {moments.length === 0
        ? "Nothing kept."
        : moments.map((moment) => (
            <p key={`${moment.at} ${moment.label}`} style={{ margin: "0.2em 0" }}>
              <b>
                {clock(moment.at)} · {moment.lane}
                {moment.phone === null ? "" : ` · ${moment.phone}`}: {moment.label}
              </b>{" "}
              {moment.explanation}
            </p>
          ))}
    </section>
  );
}

// A clip's scores as Watching shows them.
type Scores = ReturnType<typeof scoresShown>;

// A Measure's figures, red where past its limit, each named when `named`.
function Figures({ figures, named }: { readonly figures: readonly ShownFigure[]; readonly named: boolean }) {
  return figures.map((each, index) => (
    <span
      key={each.name}
      style={{ color: each.beyond ? "#c00" : undefined, fontWeight: each.beyond ? 600 : undefined }}
    >
      {index > 0 ? ", " : ""}
      {named ? `${each.name} ${each.value}` : each.value}
    </span>
  ));
}

// How the run's figure moved before → after, as its comparison judged it: the mark's colour and sign, and its words.
const MOVED: Readonly<Record<WholeRunMark["moved"], { colour: string; sign: string }>> = {
  better: { colour: "#1a9b5b", sign: "better" },
  worse: { colour: "#d93b3b", sign: "worse" },
  "about the same": { colour: "#7a8194", sign: "≈ about the same" },
};

// The whole run before → after, folded at first, its heading saying how many figures moved which way.
function WholeRun({ run }: { readonly run: Watched }) {
  const { heading, groups } = wholeRun(run);
  return (
    <details style={{ flex: "none", maxHeight: "55%", overflowY: "auto", background: "#fbfaf6", borderRadius: 8 }}>
      <summary style={{ cursor: "pointer", padding: "0.5em 0.6em" }}>
        <span style={{ fontSize: 11, color: "#7a8194", textTransform: "uppercase", letterSpacing: 0.5 }}>
          Whole run · before → after
        </span>
        <div style={{ fontSize: 13 }}>{heading}</div>
      </summary>
      {groups.map(({ row, marks }) => (
        <div key={row ?? ""} style={{ padding: "0 0.6em 0.5em" }}>
          {row === null ? null : <div style={{ fontSize: 11, color: "#7a8194", marginTop: "0.3em" }}>{row}</div>}
          {marks.map((mark) => (
            <div
              key={mark.name}
              title={mark.limit === null ? "No limit" : `Limit: ${mark.limit}`}
              style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12, padding: "0.15em 0" }}
            >
              <span>{mark.name}</span>
              <span style={{ whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                <span style={{ color: "#7a8194" }}>{mark.before} → </span>
                <b>{mark.after}</b>{" "}
                <span style={{ color: MOVED[mark.moved].colour, fontSize: "0.85em" }}>{MOVED[mark.moved].sign}</span>
              </span>
            </div>
          ))}
        </div>
      ))}
    </details>
  );
}

// The headline: one box per Measure shown first, by its first figure, a row a line, with what it means and its limit.
function Headline({ scores }: { readonly scores: Scores }) {
  const { name: tested } = scores.rows[0] as Scores["rows"][number];
  return (
    <div style={{ marginBottom: "0.4em" }}>
      <p style={{ fontSize: "0.75em", color: "#555", margin: "0 0 0.3em" }}>
        This clip's scores. The <b>{tested}</b> row is the turns this plan tests; any other row is the plain turns in
        the same clip, for comparison. <span style={{ color: "#c00" }}>Red</span> is past its limit; "none" means
        nothing reached the screen to time. Every figure is under All scores, below the Intestines.
      </p>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.4em" }}>
        {scores.headline.map((score) => (
          <div key={score.measure} style={{ border: "1px solid #ddd", borderRadius: "8px", padding: "0.4em 0.6em" }}>
            <div style={{ fontSize: "0.75em", color: "#666" }}>{score.measure}</div>
            <div style={{ fontSize: "0.65em", color: "#888", marginBottom: "0.2em" }}>
              {score.meaning} Limit: {score.limit ?? "none"}.
            </div>
            {score.byRow.map(({ row, figures }) => (
              <div key={row} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.85em" }}>
                <span style={{ color: "#666" }}>{row}</span>
                <b>
                  <Figures figures={figures} named={false} />
                </b>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

// Every score in a folded table: the words counted, then a Measure a line, a column per row of turns, then its limit.
function EveryScore({ scores }: { readonly scores: Scores }) {
  const cell = { padding: "0.25em 0.5em", borderBottom: "1px solid #eee", verticalAlign: "top" } as const;
  return (
    <details style={{ marginTop: "0.4em" }}>
      <summary style={{ cursor: "pointer", fontSize: "0.85em" }}>All scores</summary>
      <table style={{ borderCollapse: "collapse", fontSize: "0.8em", width: "100%" }}>
        <thead>
          <tr>
            {["Measure", ...scores.rows.map(({ heading }) => heading), "Limit"].map((heading) => (
              <th key={heading} style={{ ...cell, textAlign: "left" }}>
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <td style={cell}>Words</td>
            {scores.rows.map(({ name, counted }) => (
              <td key={name} style={cell}>
                {counted}
              </td>
            ))}
            <td style={cell} />
          </tr>
          {scores.every.map((score) => (
            <tr key={score.measure}>
              <td style={cell} title={score.meaning}>
                {score.measure}
              </td>
              {score.byRow.map(({ row, figures }) => (
                <td key={row} style={cell}>
                  <Figures figures={figures} named />
                </td>
              ))}
              <td style={{ ...cell, color: "#999" }}>{score.limit ?? "none"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// The Answer key beside the screen, the `current` line marked and scrolled to. Each speaker is a Source meeting's
// person, set apart from the app's Temporary voices ("Voice 1") by a label of their own, in italics.
// Which Temporary voice was which real speaker in the Test clip watched, after the change.
function WhoIsWho({ clip }: { readonly clip: WatchedClip }) {
  const { voices, neverShown, shownUnderOthers } = whoIsWho(clip);
  return (
    <section style={{ flex: "none", border: "1px solid #ddd", borderRadius: 8, padding: "6px 10px", fontSize: 13 }}>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>Who is who</div>
      {voices.map(({ voice, speaker, split }) => (
        <div key={voice}>
          {voice} ≈ <b>{speaker}</b> {split === "" ? null : <span style={{ color: "#c00" }}>· {split}</span>}
        </div>
      ))}
      {shownUnderOthers.length === 0 ? null : (
        <div style={{ color: "#c00", marginTop: 4 }}>
          Shown only as other people's voices: {shownUnderOthers.join(", ")}
        </div>
      )}
      {neverShown.length === 0 ? null : (
        <div style={{ color: "#c00", marginTop: 4 }}>Never shown: {neverShown.join(", ")}</div>
      )}
    </section>
  );
}

function AnswerKey({ current, lines }: ReturnType<typeof answerKeyAt>) {
  const marked = useRef<HTMLLIElement>(null);
  useEffect(() => {
    // In braces: newer browsers' scrollIntoView returns a promise, which React would call as the effect's cleanup.
    marked.current?.scrollIntoView({ block: "nearest" });
  }, [current]);
  return (
    <section style={{ ...PANEL, height: "auto", flex: 1, minHeight: "12em" }}>
      <h3>Answer key</h3>
      <ol style={{ listStyle: "none", padding: 0 }}>
        {lines.map(({ start, speaker, said, begun, lit }, index) => (
          <li
            key={`${start}-${speaker}`}
            ref={index === current ? marked : undefined}
            style={{ opacity: begun ? 1 : 0.5, background: lit ? "#e6f0ff" : undefined }}
          >
            <em>True speaker {speaker}</em>: {said}
          </li>
        ))}
      </ol>
    </section>
  );
}

// A Translation stretch, by its picker value `place`: the reader's screen in the phone, played on the stretch's own
// clock, as there is no audio, and one row per Clause beside it; the Flag opened moves time to when its Clause was said.
function TranslationWatching({
  run,
  place,
  stretch,
  flags,
  showing,
  flag,
  open,
}: {
  readonly run: Watched;
  readonly place: string;
  readonly stretch: WatchedStretch;
  readonly flags: ReactNode;
  readonly showing: ReadonlySet<Status>;
  readonly flag: ShownFlag | null;
  readonly open: (flag: ShownFlag) => void;
}) {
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
    setMoment(at);
  };
  const toggle = () => setRunning(running === null ? playFrom(moment, shown.end, performance.now()) : null);
  const toggled = useRef(toggle);
  toggled.current = toggle;
  useSpaceBarToggles(toggled);
  // An opened Flag moves the slider to its moment, so the phone shows what it showed then.
  useEffect(() => {
    if (flag !== null) {
      setRunning(null);
      setMoment(flag.at);
    }
  }, [flag]);
  return (
    <Columns run={run} flags={flags} screen={shown.screenAt(moment)}>
      {flag === null ? null : <FlagCard flag={flag} route="translation" />}
      <div style={{ ...ON_THE_LINE, gap: "0.6em", flex: "none" }}>
        <button
          type="button"
          onClick={toggle}
          title={running === null ? "Play" : "Pause"}
          style={{
            ...CONTROL,
            width: CONTROL.height,
            padding: 0,
            justifyContent: "center",
            borderRadius: "50%",
            background: "#222",
            borderColor: "#222",
          }}
        >
          <Icon shape={running === null ? "forward" : "pause"} colour="#fff" />
        </button>
        <span style={{ fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", color: "#444" }}>
          {clock(moment)} / {clock(shown.end)}
        </span>
        <Slider
          now={moment}
          end={shown.end}
          ticked={ticks(run, place, showing, shown.end)}
          opened={flag}
          open={open}
          seek={seek}
        />
      </div>
      <TranslationPanel {...shown.rowsAt(moment)} at={moment} />
    </Columns>
  );
}

// How a wait or a Meaning score judged at a glance is coloured.
const JUDGED = { green: "#1a9b5b", amber: "#e0a100", red: "#d93b3b" } as const;
// The Translation panel's columns: English said, Took to appear, Lag, Korean on the phone, Meaning score.
const CLAUSE_COLUMNS = "minmax(110px, 1fr) minmax(120px, 1.5fr) 52px minmax(140px, 1.5fr) 92px";
const CLAUSE_CELL = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } as const;

// One row per Clause, in the order said, at the stretch's moment `at`, the now line under the last said by then, kept
// in view as time moves.
function TranslationPanel({
  rows,
  nowAfter,
  at,
}: {
  readonly rows: readonly ClauseRow[];
  readonly nowAfter: number;
  readonly at: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const now = useRef<HTMLDivElement>(null);
  // Keeps the now line in view, centring it once it nears an edge. Guessed margins, a row or so.
  useEffect(() => {
    const scroller = box.current;
    const line = now.current;
    if (scroller === null || line === null) {
      return;
    }
    const top = line.offsetTop;
    if (top < scroller.scrollTop + 60 || top > scroller.scrollTop + scroller.clientHeight - 30) {
      scroller.scrollTop = top - scroller.clientHeight / 2;
    }
  }, [nowAfter]);
  const nowLine = (
    <div ref={now} style={{ position: "relative", height: 0, borderTop: `2px solid ${JUDGED.red}` }}>
      <span
        style={{
          position: "absolute",
          left: 8,
          top: -9,
          fontSize: 10,
          fontWeight: 700,
          color: "#fff",
          background: JUDGED.red,
          borderRadius: 8,
          padding: "0 6px",
        }}
      >
        now {clock(at)}
      </span>
    </div>
  );
  return (
    <div
      style={{
        flex: 1,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        border: "1px solid #e4e7ee",
        borderRadius: 8,
        overflow: "hidden",
      }}
    >
      <div style={{ padding: "10px 14px", fontSize: 13, color: "#4a5163", borderBottom: "1px solid #e4e7ee" }}>
        Each row is a Clause, in the order its English was said. The <b>bar</b> is how long its Korean took to reach the
        phone, its Lag; the <b>badge</b> is its Meaning score. The dashed lines mark 3 s and 5 s. Rows below the{" "}
        <span style={{ color: JUDGED.red }}>now</span> line haven't been said yet.
      </div>
      <div ref={box} style={{ position: "relative", flex: 1, minHeight: 0, overflow: "auto", scrollbarWidth: "thin" }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: CLAUSE_COLUMNS,
            gap: 14,
            padding: "6px 14px",
            fontSize: 11,
            color: "#7a8194",
            textTransform: "uppercase",
            letterSpacing: 0.5,
            borderBottom: "1px solid #e4e7ee",
            background: "#fafbfc",
            position: "sticky",
            top: 0,
            zIndex: 2,
          }}
        >
          <span>English said</span>
          <span>Took to appear</span>
          <span style={{ textAlign: "right" }}>Lag</span>
          <span>Korean on the phone</span>
          <span style={{ textAlign: "right" }}>Meaning score</span>
        </div>
        {nowAfter < 0 ? nowLine : null}
        {rows.map((row, index) => (
          // Clauses repeat their English, and rows never move, so a row is known by its place.
          <div key={index}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: CLAUSE_COLUMNS,
                gap: 14,
                alignItems: "center",
                padding: "6px 14px",
                fontSize: 13,
                borderBottom: "1px solid #e4e7ee",
                opacity: row.said ? 1 : 0.38,
              }}
            >
              <span style={CLAUSE_CELL} title={row.english}>
                {row.english}
              </span>
              <div
                style={{ position: "relative", height: 16, overflow: "hidden" }}
                title={row.bar.fades ? `${row.wait.text}: off the end of the scale` : ""}
              >
                {TOOK_TO_APPEAR_GUIDES.map((guide) => (
                  <div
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
                <div
                  style={{
                    position: "absolute",
                    top: 3,
                    left: 0,
                    height: 10,
                    width: `${row.bar.width}%`,
                    borderRadius: row.bar.fades ? 0 : "0 5px 5px 0",
                    background: row.bar.fades
                      ? `linear-gradient(90deg, ${JUDGED.red} 85%, ${JUDGED.red}33)`
                      : JUDGED[row.bar.colour],
                  }}
                />
              </div>
              <span
                style={{
                  textAlign: "right",
                  whiteSpace: "nowrap",
                  fontVariantNumeric: "tabular-nums",
                  fontSize: 12,
                  color: row.wait.slow ? JUDGED.red : "#7a8194",
                  fontWeight: row.wait.slow ? 700 : 400,
                }}
              >
                {row.wait.text}
              </span>
              <span style={CLAUSE_CELL} title={row.korean}>
                {row.korean === "• • •" ? (
                  <span style={{ color: "#7a8194", letterSpacing: 3 }}>• • •</span>
                ) : (
                  row.korean
                )}
              </span>
              <span style={{ textAlign: "right" }} title={`Meaning score ${row.drift.score}, lower is better`}>
                <span
                  style={{
                    display: "inline-block",
                    textAlign: "center",
                    borderRadius: 10,
                    padding: "1px 6px",
                    fontSize: 12,
                    fontWeight: 600,
                    color: "#fff",
                    background: JUDGED[row.drift.colour],
                    whiteSpace: "nowrap",
                  }}
                >
                  {row.drift.words}
                </span>
              </span>
            </div>
            {index === nowAfter ? nowLine : null}
          </div>
        ))}
      </div>
    </div>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
