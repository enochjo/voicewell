// The Watching page (ADR 158, ADR 159): offers the Test clips of the newest Bench run of each language, then plays a
// Phone's Recording beside the real Phone page's screen in an iPhone 14 Pro's shape, fed each message that Phone received
// at its moment in that run, then the Intestines and the Answer key. Built apart from the Phone page, so it never ships
// with the Front desk. What it shows at each moment is worked out by its data half, shown.ts; this only draws it and
// keeps the Recording's playback in step.
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { SessionView } from "../../../../../phone_page/src/session_view";
import {
  answerKeyAt,
  barAt,
  type Choice,
  type ClipShown,
  chipText,
  explanation,
  type LiveBar,
  type Moment,
  menu,
  type Runs,
  recordingAt,
  sessionAt,
  untilTap,
  watchedClip,
} from "./shown";
import type { Language, WatchedClip, WatchedPhone } from "./watching_file";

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

function Page() {
  const [runs, setRuns] = useState<Runs | null>(null);
  const [chosen, setChosen] = useState<Choice | null>(null);
  useEffect(() => {
    void fetch("/runs")
      .then((response) => response.json())
      .then(setRuns);
  }, []);
  const { groups, notKept } = menu(runs);
  // Every Test clip of both runs in one drop-down, each named with its language and its run's date and branch.
  const picker = (
    <select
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
      {chosen === null ? (
        <>
          {picker}
          {notKept.map((line) => (
            <p key={line}>{line}</p>
          ))}
        </>
      ) : (
        <Watching key={chosen.value} language={chosen.language} watched={chosen.watched} picker={picker} />
      )}
    </main>
  );
}

function Watching({
  language,
  watched,
  picker,
}: {
  readonly language: Language;
  readonly watched: WatchedClip;
  readonly picker: ReactNode;
}) {
  // Phone 1 first. One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const [chosen, setChosen] = useState(0);
  const phone = watched.phones[chosen] as WatchedPhone;
  const shown = useMemo(() => watchedClip(watched), [watched]);
  const audio = useRef<HTMLAudioElement>(null);
  // The Phone whose Recording the player holds, so its time is read on that Phone's clock, which changes only once the
  // new Recording is loaded; and the session's moment held while switching, or while it falls before that Recording.
  const loaded = useRef(watched.phones[0] as WatchedPhone);
  const held = useRef<number | null>(null);
  // The session's moment shown, in seconds.
  const [moment, setMoment] = useState(0);
  useEffect(() => {
    let frame = requestAnimationFrame(function follow() {
      const player = audio.current;
      // At the Recording's end, the session's last screen, with what arrived after it, such as the Voice names the
      // Bench gives at the clip's end (spec #615, story 23).
      const atEnd = player !== null && player.duration > 0 && player.currentTime >= player.duration;
      setMoment(
        held.current ?? (atEnd ? Number.POSITIVE_INFINITY : sessionAt(loaded.current, player?.currentTime ?? 0)),
      );
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  // Switching keeps the session's moment: the new Phone's Recording starts where that moment falls on it, or, for a
  // moment before its tap, stays at its start, paused, the moment held until it is played or moved.
  const choose = (next: number) => {
    const player = audio.current;
    if (player === null || next === chosen) {
      return;
    }
    const kept = held.current ?? sessionAt(loaded.current, player.currentTime);
    held.current = kept;
    const playing = !player.paused;
    const phoneNext = watched.phones[next] as WatchedPhone;
    player.addEventListener(
      "loadedmetadata",
      () => {
        loaded.current = phoneNext;
        const second = recordingAt(phoneNext, kept);
        if (second < 0) {
          const letGo = () => {
            held.current = null;
          };
          player.addEventListener("play", letGo, { once: true });
          player.addEventListener("seeking", letGo, { once: true });
          return;
        }
        player.currentTime = second;
        held.current = null;
        if (playing) {
          void player.play();
        }
      },
      { once: true },
    );
    setChosen(next);
  };
  // Widths dragged by the bars, in pixels; null until dragged, the page's own widths.
  const [phoneWidth, setPhoneWidth] = useState<number | null>(null);
  const [keyWidth, setKeyWidth] = useState<number | null>(null);
  // The moment picked, explained in the Intestines; the Recording's speed; and its length, once loaded, for the slider.
  const [picked, setPicked] = useState<Moment | null>(null);
  const [speed, setSpeed] = useState(1);
  const [duration, setDuration] = useState(0);
  // Paused at the session's moment `session`: its Recording's second, or, before its tap, the start, the moment held
  // until it is played or moved, as switching Phones does.
  const seek = (session: number) => {
    const player = audio.current;
    if (player === null) {
      return;
    }
    player.pause();
    const second = recordingAt(loaded.current, session);
    if (second >= 0) {
      held.current = null;
      player.currentTime = second;
      return;
    }
    player.currentTime = 0;
    player.addEventListener(
      "seeked",
      () => {
        held.current = session;
        const letGo = () => {
          held.current = null;
        };
        player.addEventListener("play", letGo, { once: true });
        player.addEventListener("seeking", letGo, { once: true });
      },
      { once: true },
    );
  };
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
      const player = audio.current;
      if (
        event.key !== " " ||
        player === null ||
        event.target instanceof HTMLSelectElement ||
        event.target instanceof HTMLAudioElement
      ) {
        return;
      }
      event.preventDefault();
      if (player.paused) {
        void player.play();
      } else {
        player.pause();
      }
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, []);
  const screen = shown.screenAt(chosen, moment);
  const beforeTap = untilTap(phone, moment);
  return (
    <>
      <header style={{ display: "flex", flexWrap: "wrap", gap: "0.6em 1.2em", alignItems: "center" }}>
        {picker}
        <label>
          Phone{" "}
          <select value={chosen} onChange={(event) => choose(Number(event.target.value))}>
            {watched.phones.map((each, number) => (
              <option key={each.name} value={number}>
                {each.name}
              </option>
            ))}
          </select>
        </label>
        {/* biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions. */}
        <audio
          ref={audio}
          controls
          src={`/recordings/${language}/${watched.name}/${phone.name}`}
          onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
        />
      </header>
      <p style={{ fontSize: "0.8em", color: "#555", margin: "0.4em 0" }}>{watched.measures.join(" · ")}</p>
      {/* Speed at normal pitch, which every panel follows, as it follows the Recording's time; a new Recording loads at
          the default rate, so both are set. */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4em", alignItems: "center", margin: "0.4em 0" }}>
        {[0.25, 0.5, 1, 2].map((each) => (
          <button
            type="button"
            key={each}
            aria-pressed={each === speed}
            onClick={() => {
              const player = audio.current;
              if (player !== null) {
                player.defaultPlaybackRate = each;
                player.playbackRate = each;
              }
              setSpeed(each);
            }}
            style={{ fontWeight: each === speed ? 700 : undefined, background: each === speed ? "#dde8ff" : undefined }}
          >
            {each}×
          </button>
        ))}
        <button type="button" title="Previous moment" onClick={() => step(-1)}>
          ◀ moment
        </button>
        <button type="button" title="Next moment" onClick={() => step(1)}>
          moment ▶
        </button>
        <input
          type="range"
          aria-label="Time"
          min={0}
          max={duration}
          step={0.01}
          value={Number.isFinite(moment) ? Math.max(0, recordingAt(loaded.current, moment)) : duration}
          onChange={(event) => {
            if (audio.current !== null) {
              audio.current.currentTime = Number(event.target.value);
            }
          }}
          style={{ flex: 1, minWidth: "10em" }}
        />
        <span style={{ fontVariantNumeric: "tabular-nums" }}>
          {(Number.isFinite(moment) ? moment : sessionAt(loaded.current, duration)).toFixed(2)} s
        </span>
      </div>
      {beforeTap !== null ? (
        <p role="status">
          {phone.name} hadn't started recording yet at this moment; its Recording starts when it tapped, about{" "}
          {Math.round(beforeTap)} seconds later.
        </p>
      ) : null}
      {/* Phone, Intestines, Answer key. The phone is as wide as its iPhone 14 Pro shape allows at the panels' height,
          and never wider than a quarter of the window, so it shrinks, keeping its shape, rather than push the others off.
          A bar between each two panels drags their widths; heights never change, and widths reset on reload. */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `${phoneWidth === null ? `min(413px, calc(${PANEL_HEIGHT} * 413 / 872), 25vw)` : `${phoneWidth}px`} 10px 1fr 10px ${keyWidth === null ? "28em" : `${keyWidth}px`}`,
          gap: "0.4em",
          alignItems: "start",
        }}
      >
        {/* A container, so the text inside the phone scales with its width: 16px at its true 413px. */}
        <section style={{ containerType: "inline-size" }}>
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
            const height = bar.nextElementSibling?.getBoundingClientRect().height ?? 872;
            setPhoneWidth(Math.max(160, Math.min(413, (height * 413) / 872, width)));
          }}
        />
        <Intestines
          shown={shown}
          now={moment}
          phone={phone.name}
          picked={picked}
          pick={(each) => {
            setPicked(each);
            audio.current?.pause();
          }}
          pause={() => audio.current?.pause()}
          seek={(session) => {
            const player = audio.current;
            if (player !== null) {
              player.currentTime = Math.max(0, recordingAt(loaded.current, session));
            }
          }}
          translated={language === "korean"}
        />
        <ResizeBar
          title="Drag to resize the Answer key"
          from={(bar) => bar.nextElementSibling}
          resize={(width) => setKeyWidth(Math.max(220, Math.min(900, width)))}
          leftwardGrows
        />
        <AnswerKey {...answerKeyAt(watched, moment)} />
      </div>
    </>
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

// The middle panel: the clip's key moments in their lanes about a red now-line at `now`, past ones solid and future
// ones faded, other Phones' than `phone` thin grey ticks and bars at the lane's foot, a line for each other Phone, in
// their order, so each sits at one height all clip. Clicking a moment picks it, drawn in its own colour and explained at
// the panel's foot, and pauses playback. Zoom, by buttons or the wheel, stretches the lanes sideways about the red line,
// never repacking rows; dragging the lanes pauses and `seek`s the session's moment, and a still click still picks.
// It is `translated` unless its run was read as heard.
function Intestines({
  shown,
  now,
  phone,
  picked,
  pick,
  pause,
  seek,
  translated,
}: {
  readonly shown: ClipShown;
  readonly now: number;
  readonly phone: string;
  readonly picked: Moment | null;
  readonly pick: (moment: Moment) => void;
  readonly pause: () => void;
  readonly seek: (session: number) => void;
  readonly translated: boolean;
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
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      zoom(event.deltaY > 0 ? 1.15 : 0.87);
    };
    box.addEventListener("wheel", wheel, { passive: false });
    return () => box.removeEventListener("wheel", wheel);
  }, []);
  const at = shown.lanesAt(now);
  const x = (time: number) => 50 + ((time - at) / shownEitherSide) * 50;
  return (
    <section style={{ ...PANEL, display: "flex", flexDirection: "column", padding: 0 }}>
      <div style={{ display: "flex", gap: "0.4em", alignItems: "center", padding: "0.3em", fontSize: "0.8em" }}>
        <button type="button" title="Zoom in" onClick={() => zoom(0.5)}>
          +
        </button>
        <button type="button" title="Zoom out" onClick={() => zoom(2)}>
          −
        </button>
        <span>showing {Math.round(shownEitherSide * 2)} s</span>
      </div>
      <div
        ref={lanesBox}
        onPointerDown={(down) => {
          // A drag of more than 4px moves through time: a full width of drag is the seconds shown.
          const width = down.currentTarget.getBoundingClientRect().width;
          const from = at;
          dragged.current = false;
          const move = (event: PointerEvent) => {
            const moved = event.clientX - down.clientX;
            if (!dragged.current && Math.abs(moved) <= 4) {
              return;
            }
            if (!dragged.current) {
              dragged.current = true;
              pause();
            }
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
                // A run read as heard has nothing to translate: its Translation lane is one thin row.
                height:
                  lane === "Translation" && !translated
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
                {lane === "Translation" && !translated && " · nothing to translate: this run is read as heard"}
              </span>
              {bars.map(({ bar, row }, index) => {
                const left = x(bar.start);
                const right = x(bar.end);
                if (right < -5 || left > 105) {
                  return null;
                }
                // Darker up to the now-line, pale after; its words and a click's explanation are the message sent by now.
                const { done, shownNow, label } = barAt(lane, bar, at);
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
                      opacity: isPicked ? 1 : moment.at > at ? 0.5 : 1,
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
                const { shownNow } = barAt(lane, other, at);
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
                      opacity: isPicked ? 1 : other.start > at ? 0.25 : 0.6,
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
      <p
        style={{ margin: 0, padding: "0.5em", background: "#222", color: "#fff", fontSize: "0.85em", minHeight: "3em" }}
      >
        {explanation(picked, at)}
      </p>
    </section>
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
    <section style={PANEL}>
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
