// The Watching page: offers the Test clips of one side of a Hearing run, named at its top, then plays a Phone's Recording
// beside the real Phone page's screen in an iPhone 14 Pro's shape, fed each message that Phone received at its moment
// in that run, then the Intestines and the Answer key. Built apart from the Phone page, so it never ships with the
// Front desk.
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { SessionView } from "../../../../../../phone_page/src/session_view";
import {
  answerKeyAt,
  barAt,
  type Choice,
  type ClipShown,
  chipText,
  clipShown,
  clock,
  explanation,
  heading,
  heardAt,
  type LiveBar,
  type Moment,
  menu,
  playFrom,
  type Silent,
  scoresShown,
  sessionAt,
  sessionBar,
  silentAt,
} from "./shown";
import type { ShownFigure, Watched, WatchedClip, WatchedPhone } from "./watching_file";

// The panels' one height: an iPhone 14 Pro's 852-point screen in its 10-point frame, or less when the window is short.
const PANEL_HEIGHT = "min(872px, 80vh)";
const PANEL = {
  height: PANEL_HEIGHT,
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

// A cell of the playback row: one control tall, its contents centred on the row's line.
const ON_THE_LINE = { height: CONTROL.height, display: "flex", alignItems: "center" } as const;

function Page() {
  const [watched, setWatched] = useState<Watched | null>(null);
  const [chosen, setChosen] = useState<Choice | null>(null);
  useEffect(() => {
    void fetch("/watched")
      .then((response) => response.json())
      .then(setWatched);
  }, []);
  const groups = menu(watched);
  // Every Test clip the side played in one drop-down, under its situation.
  const picker = (
    <select
      aria-label="Clip"
      style={{ ...CONTROL, minWidth: "14em" }}
      value={chosen?.value ?? ""}
      onChange={(event) => {
        const choice = groups.flatMap((group) => group.choices).find(({ value }) => value === event.target.value);
        if (choice !== undefined) {
          setChosen(choice);
        }
      }}
    >
      <option value="" disabled>
        Pick a Test clip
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
    <main style={{ fontFamily: "system-ui" }}>
      {/* Which run and which side, always in sight, so one is never taken for the other. */}
      {watched !== null && (
        <h1 style={{ fontSize: "0.75em", fontWeight: 400, color: "#888", margin: "0 0 0.6em" }}>{heading(watched)}</h1>
      )}
      {chosen === null ? picker : <Watching key={chosen.value} watched={chosen.watched} picker={picker} />}
    </main>
  );
}

function Watching({ watched, picker }: { readonly watched: WatchedClip; readonly picker: ReactNode }) {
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
  // Widths dragged by the bars, in pixels; null until dragged, the page's own widths.
  const [phoneWidth, setPhoneWidth] = useState<number | null>(null);
  const [keyWidth, setKeyWidth] = useState<number | null>(null);
  // The moment picked, explained in the Intestines.
  const [picked, setPicked] = useState<Moment | null>(null);
  // The next or previous moment shown, paused there and picked.
  const step = (by: 1 | -1) => {
    const landing = shown.step(phone.name, picked, moment, by);
    if (landing !== undefined) {
      setPicked(landing);
      seek(landing.at);
    }
  };
  // The space bar plays and pauses, unless a drop-down or the player itself, which has its own, has the keyboard.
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
  const screen = shown.screenAt(chosen, moment);
  return (
    <>
      {/* Phone, Intestines, Answer key. The phone is as wide as its iPhone 14 Pro shape allows at the panels' height,
          and never wider than a quarter of the window, so it shrinks, keeping its shape, rather than push the others off.
          A bar between each two panels drags their widths; heights never change, and widths reset on reload. */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `${phoneWidth === null ? `min(413px, calc(${PANEL_HEIGHT} * 413 / 872), 25vw)` : `${phoneWidth}px`} 10px 1fr 10px ${keyWidth === null ? "28em" : `${keyWidth}px`}`,
          gap: "1.4em 0.4em",
          alignItems: "start",
        }}
      >
        {/* One line: the pickers over the Phone, and the whole player inside the Intestines' width; every control is one
            height, so their centres and the bar's share that line. */}
        <div style={{ ...ON_THE_LINE, gap: "0.6em" }}>
          <span style={{ display: "flex", gap: "0.4em", alignItems: "center", color: "#666" }}>Clip {picker}</span>
          <label style={{ display: "flex", gap: "0.4em", alignItems: "center", color: "#666", marginLeft: "0.6em" }}>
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
        {/* biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions. */}
        <audio
          ref={audio}
          src={`/recordings/${watched.name}/${phone.name}`}
          onLoadedMetadata={arrived}
          style={{ display: "none" }}
        />
        <div style={{ ...ON_THE_LINE, gridColumn: 3, gap: "0.6em", padding: "0 4%" }}>
          <span style={{ fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", color: "#444" }}>
            {clock(moment)} / {clock(shown.end)}
          </span>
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
          <SessionBar phone={phone} now={moment} end={shown.end} seek={seek} />
          <button type="button" title="Previous moment" onClick={() => step(-1)} style={CONTROL}>
            <Icon shape="back" colour="#222" /> Previous
          </button>
          <button type="button" title="Next moment" onClick={() => step(1)} style={CONTROL}>
            Next <Icon shape="forward" colour="#222" />
          </button>
        </div>
        {/* A container, so the text inside the phone scales with its width: 16px at its true 413px. */}
        <section style={{ gridColumn: 1, containerType: "inline-size" }}>
          <div
            style={{
              border: "10px solid #222",
              borderRadius: "55px",
              padding: "3.2em 0.8em 1.5em",
              boxSizing: "border-box",
              width: "100%",
              aspectRatio: "413 / 872",
              overflowY: "auto",
              fontSize: "calc(100cqw * 16 / 413)",
            }}
          >
            {screen.kind === "in_session" ? <SessionView screen={screen} reducedMotion={false} /> : null}
          </div>
        </section>
        {/* The phone keeps its shape, so it grows no taller than the Intestines beside it: at most 413px wide. */}
        <ResizeBar
          title="Drag to resize the Phone"
          from={(bar) => bar.previousElementSibling}
          resize={(width, bar) => {
            const height = bar.nextElementSibling?.firstElementChild?.getBoundingClientRect().height ?? 872;
            setPhoneWidth(Math.max(160, Math.min(413, (height * 413) / 872, width)));
          }}
        />
        <div>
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
          <EveryScore scores={scores} />
        </div>
        <ResizeBar
          title="Drag to resize the Answer key"
          from={(bar) => bar.nextElementSibling}
          resize={(width) => setKeyWidth(Math.max(220, Math.min(900, width)))}
          leftwardGrows
        />
        {/* On a short window the column scrolls rather than squeeze the Answer key out of sight. */}
        <div style={{ height: PANEL_HEIGHT, display: "flex", flexDirection: "column", overflowY: "auto" }}>
          <Headline scores={scores} />
          <AnswerKey {...answerKeyAt(watched, moment)} />
        </div>
      </div>
    </>
  );
}

// One time bar over the whole session to its `end`, the same for every Phone, so a Phone that tapped late is watched
// from the start; before `phone`'s tap the bar is striped and plays in silence.
function SessionBar({
  phone,
  now,
  end,
  seek,
}: {
  readonly phone: WatchedPhone;
  readonly now: number;
  readonly end: number;
  readonly seek: (session: number) => void;
}) {
  const { length, tapShare, nowShare, silence } = sessionBar(phone, now, end);
  return (
    <div style={{ flex: 1, minWidth: "4em", position: "relative", height: CONTROL.height }}>
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: 0,
          right: 0,
          height: "6px",
          marginTop: "-3px",
          borderRadius: "3px",
          background: "#d0d0d0",
          overflow: "hidden",
        }}
      >
        {tapShare > 0 ? (
          <div
            style={{
              position: "absolute",
              inset: 0,
              width: `${tapShare}%`,
              background: "repeating-linear-gradient(45deg, #d6d6d6 0 4px, #ececec 4px 8px)",
            }}
          />
        ) : null}
        <div
          style={{
            position: "absolute",
            left: `${tapShare}%`,
            top: 0,
            bottom: 0,
            width: `${Math.max(0, nowShare - tapShare)}%`,
            background: "#555",
          }}
        />
      </div>
      {silence !== null ? (
        <>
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
              top: "calc(100% + 2px)",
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
      ) : null}
      <input
        type="range"
        aria-label="Time"
        min={0}
        max={length}
        step={0.01}
        value={Math.min(now, length)}
        onChange={(event) => seek(Number(event.target.value))}
        style={{ position: "absolute", inset: 0, width: "100%", margin: 0, opacity: 0, cursor: "pointer" }}
      />
      <div
        style={{
          position: "absolute",
          top: "50%",
          marginTop: "-8px",
          left: `calc(${nowShare}% - 8px)`,
          width: "16px",
          height: "16px",
          borderRadius: "50%",
          background: "#333",
          pointerEvents: "none",
        }}
      />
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

// A bar between two panels: dragging it sets the width of the panel `from` names, starting from its width as shown; for
// the panel on the bar's right, `leftwardGrows`, dragging left grows it.
function ResizeBar({
  title,
  from,
  resize,
  leftwardGrows = false,
}: {
  readonly title: string;
  readonly from: (bar: HTMLElement) => Element | null;
  readonly resize: (width: number, bar: HTMLElement) => void;
  readonly leftwardGrows?: boolean;
}) {
  const [dragging, setDragging] = useState(false);
  return (
    <div
      title={title}
      onPointerDown={(down) => {
        down.preventDefault();
        const bar = down.currentTarget;
        const start = from(bar)?.getBoundingClientRect().width ?? 0;
        bar.setPointerCapture(down.pointerId);
        setDragging(true);
        const move = (event: PointerEvent) => {
          const moved = event.clientX - down.clientX;
          resize(start + (leftwardGrows ? -moved : moved), bar);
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
      style={{
        height: PANEL_HEIGHT,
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
  Cleanup: "#c0392b",
  Translation: "#d68a00",
  "Sent to Phone": "#555",
};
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
    <section style={{ ...PANEL, display: "flex", flexDirection: "column", padding: 0 }}>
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
                {chips.map(({ moment, row, next }, index) => {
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
                        background: isPicked ? PICKED : "#fff",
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

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
