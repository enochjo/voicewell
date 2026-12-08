// The Watching page (ADR 158, ADR 159): offers the Test clips of the newest Bench run of each language, then plays a
// Phone's Recording beside the real Phone page's screen in an iPhone 14 Pro's shape, fed each message that Phone received
// at its moment in that run, then the Intestines and the Answer key. Built apart from the Phone page, so it never ships
// with the Front desk.
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import type { ToPhone } from "../../../../../phone_page/src/phone_link";
import { next, opened, type Screen, type Step } from "../../../../../phone_page/src/pure_piece";
import { SessionView } from "../../../../../phone_page/src/session_view";

// shortcut: these shapes are written by hand here and again in report/screens.py, not generated as the Phone link's
// browser half is (ADR 111); generate both from one definition if they grow or drift.
// What a Phone received, as a Bench run kept it: each message `at` seconds on the session's clock, as it was sent.
interface Received {
  readonly at: number;
  readonly message: unknown;
}
// Its Recording is on its own clock, from its tap: see recordingAt.
interface PhoneToWatch {
  readonly name: string;
  readonly received: readonly Received[];
  readonly recording_at_session_start: number;
  readonly recording_seconds_per_session_second: number;
}
// A line of the Answer key: who truly said it, a Source meeting's person, and when, in seconds on Phone 1's clock.
interface AnswerLine {
  readonly speaker: string;
  readonly start_s: number;
  readonly end_s: number;
  readonly words: readonly { readonly text: string }[];
}
// A key moment inside the app, `at` seconds on the session's clock, of the Phone named `phone` or of the whole session.
interface Moment {
  readonly at: number;
  readonly lane: string;
  readonly phone: string | null;
  readonly label: string;
  readonly explanation: string;
  // For a Hearing moment of words heard, the Live line they fed; absent in a run kept before it was.
  readonly live_line?: number | null;
}
interface Watched {
  readonly scenario: string;
  readonly name: string;
  readonly phones: readonly PhoneToWatch[];
  readonly answer_key: readonly AnswerLine[];
  // Each Measure said in a sentence, as the Bench run scored this clip.
  readonly measures: readonly string[];
  // Its Intestines, in the order said, or null when the run was played with --no-intestines.
  readonly intestines: readonly Moment[] | null;
}
// The newest Bench run of a language that kept its screens: when it started, its branch, and each Test clip it played.
interface SavedRun {
  readonly started: string;
  readonly branch: string;
  readonly clips: readonly Watched[];
}
type Language = "english" | "korean";
const LANGUAGES: readonly { readonly language: Language; readonly named: string; readonly run: string }[] = [
  { language: "english", named: "English", run: "scripts/bench" },
  { language: "korean", named: "Korean", run: "scripts/bench --translate" },
];

// A Phone page opened from an Invite link, so the first message it received, its state, lets it into the session.
const JOINING = "http://watching/?session_address=http%3A%2F%2Fsession&invite=watching";

// Every screen the Phone page showed, from when, in order: each message fed to the pure piece at its moment, and each
// highlight ended when the page's timer would have ended it, on the same clock. Made once, so dragging to any moment
// shows the screen exactly as it was then, no message fed twice or skipped.
function screens(received: readonly Received[]): { readonly at: number; readonly screen: Screen }[] {
  let screen = opened(JOINING).screen;
  const shown = [{ at: Number.NEGATIVE_INFINITY, screen }];
  const highlightsEnding: { at: number; correction: number }[] = [];
  const take = (at: number, step: Step) => {
    screen = step.screen;
    for (const effect of step.effects) {
      if (effect.kind === "highlight_for") {
        highlightsEnding.push({ at: at + effect.seconds, correction: effect.correction });
      }
    }
    shown.push({ at, screen });
  };
  const endHighlightsUntil = (until: number) => {
    highlightsEnding.sort((one, other) => one.at - other.at);
    for (let ending = highlightsEnding[0]; ending !== undefined && ending.at <= until; ending = highlightsEnding[0]) {
      highlightsEnding.shift();
      take(ending.at, next(screen, { kind: "highlight_over", correction: ending.correction }));
    }
  };
  for (const { at, message } of received) {
    endHighlightsUntil(at);
    take(at, next(screen, { kind: "message_arrived", text: JSON.stringify(message) }));
  }
  endHighlightsUntil(Number.POSITIVE_INFINITY);
  return shown;
}

// The second of `phone`'s Recording heard at the session's moment `session`, negative before its tap, and back. The
// Answer key is on Phone 1's Recording, so the session's moment reaches it through recordingAt(phones[0], ...).
export function recordingAt(phone: PhoneToWatch, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: PhoneToWatch, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

// The screen shown at `at`: the last that began by then.
function screenAt(shown: readonly { readonly at: number; readonly screen: Screen }[], at: number): Screen {
  let low = 0;
  let high = shown.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if ((shown[middle]?.at ?? 0) <= at) {
      low = middle;
    } else {
      high = middle - 1;
    }
  }
  return (shown[low] as { readonly screen: Screen }).screen;
}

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
  const [runs, setRuns] = useState<Readonly<Record<Language, SavedRun | null>> | null>(null);
  const [chosen, setChosen] = useState<{ readonly language: Language; readonly watched: Watched } | null>(null);
  useEffect(() => {
    void fetch("/runs")
      .then((response) => response.json())
      .then(setRuns);
  }, []);
  // Every Test clip of both runs in one drop-down, each named with its language and its run's date and branch.
  const picker = (
    <select
      value={chosen === null ? "" : `${chosen.language} ${chosen.watched.name}`}
      onChange={(event) => {
        for (const { language } of LANGUAGES) {
          const watched = runs?.[language]?.clips.find((clip) => `${language} ${clip.name}` === event.target.value);
          if (watched !== undefined) {
            setChosen({ language, watched });
          }
        }
      }}
    >
      <option value="" disabled>
        Pick a Test clip
      </option>
      {LANGUAGES.map(({ language, named }) => {
        const saved = runs?.[language];
        if (saved === undefined || saved === null) {
          return null;
        }
        return [...new Set(saved.clips.map((clip) => clip.scenario))].map((scenario) => (
          <optgroup key={`${language} ${scenario}`} label={`${scenario}, ${named}`}>
            {saved.clips
              .filter((clip) => clip.scenario === scenario)
              .map((clip) => (
                <option key={clip.name} value={`${language} ${clip.name}`}>
                  {`${clip.name} (${named}, ${saved.branch}, ${saved.started})`}
                </option>
              ))}
          </optgroup>
        ));
      })}
    </select>
  );
  const notKept = LANGUAGES.filter(({ language }) => runs?.[language] === null).map(({ run }) => (
    <p key={run}>No {run} run has kept its screens yet.</p>
  ));
  return (
    <main style={{ fontFamily: "system-ui" }}>
      {chosen === null ? (
        <>
          {picker}
          {notKept}
        </>
      ) : (
        <Watching
          key={`${chosen.language} ${chosen.watched.name}`}
          language={chosen.language}
          watched={chosen.watched}
          picker={picker}
        />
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
  readonly watched: Watched;
  readonly picker: ReactNode;
}) {
  // Phone 1 first. One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const [chosen, setChosen] = useState(0);
  const phone = watched.phones[chosen] as PhoneToWatch;
  const shown = useMemo(() => watched.phones.map((each) => screens(each.received)), [watched]);
  const sent = useMemo(() => sentToPhones(watched.phones), [watched]);
  const audio = useRef<HTMLAudioElement>(null);
  // The Phone whose Recording the player holds, so its time is read on that Phone's clock, which changes only once the
  // new Recording is loaded; and the session's moment held while switching, or while it falls before that Recording.
  const loaded = useRef(watched.phones[0] as PhoneToWatch);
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
    const phoneNext = watched.phones[next] as PhoneToWatch;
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
  // The moments a step can land on, in time order: each chip drawn, and each of the watched Phone's bars' first moment,
  // a bar being one step; other Phones' ticks are skipped. A run that didn't keep its Intestines draws none.
  const steppable = useMemo(() => {
    const moments = watched.intestines;
    if (moments === null) {
      return [];
    }
    return [
      ...moments.filter((each) => each.live_line == null),
      ...sent.moments,
      ...[...hearingBars(moments), ...sent.bars].map((bar) => bar.sends[0] as Moment),
    ]
      .filter((each) => isWatched(each, phone.name))
      .sort((one, other) => one.at - other.at);
  }, [watched, sent, phone]);
  // The next or previous moment shown, from the one picked if playback is still on it, else from now; paused there and
  // picked.
  const step = (by: 1 | -1) => {
    const index = picked !== null && Math.abs(picked.at - moment) < 0.01 ? steppable.indexOf(picked) : -1;
    const landing =
      index >= 0
        ? steppable[index + by]
        : by > 0
          ? steppable.find((each) => each.at > moment)
          : steppable.findLast((each) => each.at < moment);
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
  const screen = screenAt(shown[chosen] ?? [], moment);
  const beforeTap = recordingAt(phone, moment) < 0;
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
      {beforeTap ? (
        <p role="status">
          {phone.name} hadn't started recording yet at this moment; its Recording starts when it tapped, about{" "}
          {Math.round(sessionAt(phone, 0) - moment)} seconds later.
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
          moments={watched.intestines}
          sent={sent}
          now={moment}
          phone={phone.name}
          phones={watched.phones}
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
        <AnswerKey lines={watched.answer_key} at={recordingAt(watched.phones[0] as PhoneToWatch, moment)} />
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

// The lanes, top to bottom in the order the work flows; Sent to Phone is drawn from what each Phone received.
const LANES: readonly { readonly lane: string; readonly colour: string }[] = [
  { lane: "Hearing", colour: "#2b7bd6" },
  { lane: "Who said it", colour: "#8e44ad" },
  { lane: "Lines", colour: "#1e9e5a" },
  { lane: "Cleanup", colour: "#c0392b" },
  { lane: "Translation", colour: "#d68a00" },
  { lane: "Sent to Phone", colour: "#555" },
];
// The colour of the moment picked, unlike any lane's.
const PICKED = "#c2185b";
// Seconds shown either side of the red now-line at first; zoom keeps it within 1 and 30, about 2 to 60 shown.
const SHOWN_EITHER_SIDE = 8;
// Each moment's row is packed once per clip at this fixed scale, 16 s across 800 px, so rows never move as time does.
const PACKED_SECONDS_PER_PX = 16 / 800;
// A row's height, in ems, and the room above the first for the lane's name.
const ROW = 1.6;
const NAME_ROOM = 1.3;
// The most rows of chips, and of bars, a lane grows, so all six fit the panel; one past them shares the last row, a
// chip's neighbour there shortened to make room, a bar drawn over the one before.
const MOST_ROWS = 3;
// Each other Phone's thin line of grey ticks, and the gap below it, in px: tall enough to click.
const GREY_LINE = 6;
const GREY_GAP = 2;

// The watched Phone's own, or the whole session's: drawn in full, the rest as thin grey ticks, a line per Phone.
const isWatched = (each: { readonly phone: string | null }, phone: string) =>
  each.phone === null || each.phone === phone;

const chipText = (moment: Moment) => (moment.phone === null ? "" : `${moment.phone} `) + moment.label;

// Each moment's row in its lane, and when the next moment in that row starts, if one does: the first row free by the
// moment's time, a row free again once its chip ends at the packing scale.
function packed(moments: readonly Moment[]): { readonly row: number; readonly next: number | undefined }[] {
  const rows: number[] = [];
  const ends: number[] = [];
  for (const moment of moments) {
    let row = ends.findIndex((end) => end <= moment.at);
    if (row < 0) {
      row = Math.min(ends.length, MOST_ROWS - 1);
    }
    const pixels = Math.min(200, chipText(moment).length * 7 + 14);
    ends[row] = moment.at + (pixels + 8) * PACKED_SECONDS_PER_PX;
    rows.push(row);
  }
  return rows.map((row, index) => ({
    row,
    next: moments.find((_, later) => later > index && rows[later] === row)?.at,
  }));
}

// A Live line as a Phone was sent it, from its first words until it ended: each message that grew it, then its end,
// each a moment, so a click on the bar explains the one at the now-line.
interface LiveBar {
  readonly start: number;
  readonly end: number;
  readonly sends: readonly Moment[];
  // The Phone that heard it, for a Hearing bar, one Phone's beats that fed one Live line; else the Phone sent it.
  readonly phone: string;
  // Its end, if it was sent one.
  readonly ended?: Moment | undefined;
}
interface SentToPhone {
  readonly bars: readonly LiveBar[];
  readonly moments: readonly Moment[];
}

// The Sent to Phone lane: every Phone's sends, in time order, built from the very messages each screen was fed, so it
// agrees with the screens.
function sentToPhones(phones: readonly PhoneToWatch[]): SentToPhone {
  const each = phones.map(sentToPhone);
  return {
    bars: each.flatMap((sent) => sent.bars).sort((one, other) => one.start - other.start),
    moments: each.flatMap((sent) => sent.moments).sort((one, other) => one.at - other.at),
  };
}

// The Sent to Phone lane of `phone` alone.
function sentToPhone(phone: PhoneToWatch): SentToPhone {
  const lines = new Map<number, Moment[]>();
  const worded = new Set<Moment>();
  const ends = new Map<number, Moment>();
  const moments: Moment[] = [];
  const said = (at: number, label: string, explanation: string): Moment => ({
    at,
    lane: "Sent to Phone",
    phone: phone.name,
    label,
    explanation,
  });
  for (const { at, message } of phone.received) {
    const sent = message as ToPhone;
    switch (sent.kind) {
      case "live_line": {
        const sends = lines.get(sent.id) ?? [];
        lines.set(sent.id, sends);
        const words = `${sent.final} ${sent.provisional}`.trim();
        // A Live line is sent before its first word, and a later send can take all its words back.
        const tookBack = sends.some((each) => worded.has(each));
        if (words === "") {
          sends.push(
            said(
              at,
              tookBack ? "words taken back" : "no words yet",
              `Live line ${sent.id} was sent with no words` +
                (tookBack ? ", all it had taken back" : ", none heard yet") +
                ": the Phone shows listening dots.",
            ),
          );
        } else {
          const send = said(
            at,
            `"${words}"`,
            `Live line ${sent.id} was sent its words so far: "${sent.final}" settled` +
              (sent.provisional === "" ? "." : `, and "${sent.provisional}" still a guess that may change.`),
          );
          worded.add(send);
          sends.push(send);
        }
        break;
      }
      case "live_line_ended": {
        const end = said(at, "ended", `Live line ${sent.id} ended: the Phone stops showing it as still being said.`);
        ends.set(sent.id, end);
        lines.get(sent.id)?.push(end);
        break;
      }
      case "hosts_phone":
      case "guests_phone":
        moments.push(said(at, "joined", "The session told the Phone it had joined, and where to send its Recording."));
        break;
      case "line_saved":
        moments.push(
          said(
            at,
            `Saved line ${sent.id}`,
            `Saved line ${sent.id} was sent, from Live line ${sent.live_line}: Voice ${sent.voice} said "${sent.words}".`,
          ),
        );
        break;
      case "voice_changed":
        moments.push(
          said(
            at,
            `Voice ${sent.was} → Voice ${sent.voice}`,
            `The lines shown as Voice ${sent.was} are now shown as Voice ${sent.voice}.`,
          ),
        );
        break;
      case "voice_named":
        moments.push(
          said(
            at,
            `Voice ${sent.voice} named ${sent.name}`,
            `Voice ${sent.voice}'s lines now show the name ${sent.name}.`,
          ),
        );
        break;
      case "corrected":
        moments.push(
          said(
            at,
            "corrected",
            `The ${sent.lines.length} lines and ${sent.bubbles.length} Bubbles just sent again were changed by the ` +
              "Correction pass; the Phone highlights them for about 2 seconds.",
          ),
        );
        break;
      case "bubble":
        moments.push(said(at, `Bubble ${sent.id}`, `Bubble ${sent.id} was sent, translated: "${sent.translated}".`));
        break;
      case "bubble_ended":
        moments.push(
          said(at, `Bubble ${sent.id} ended`, `Bubble ${sent.id} ended: the Phone stops showing it as growing.`),
        );
        break;
    }
  }
  // A Live line never ended still shows, at least half a second wide.
  const bars = [...lines].map(([id, sends]) => {
    const start = (sends[0] as Moment).at;
    const end = Math.max(start + 0.5, (sends.at(-1) as Moment).at);
    return { start, end, sends, phone: phone.name, ended: ends.get(id) };
  });
  return { bars, moments };
}

// The Hearing bars, one per Phone and Live line its beats fed.
function hearingBars(moments: readonly Moment[]): LiveBar[] {
  const byPhone = new Map<string, Map<number, Moment[]>>();
  for (const moment of moments) {
    if (moment.lane === "Hearing" && moment.phone !== null && moment.live_line != null) {
      const lines = byPhone.get(moment.phone) ?? new Map<number, Moment[]>();
      byPhone.set(moment.phone, lines);
      lines.set(moment.live_line, [...(lines.get(moment.live_line) ?? []), moment]);
    }
  }
  return [...byPhone].flatMap(([phone, lines]) =>
    [...lines.values()].map((beats) => {
      const start = (beats[0] as Moment).at;
      return { start, end: (beats.at(-1) as Moment).at + 0.5, sends: beats, phone };
    }),
  );
}

// Each bar's row: the first row free by its start.
function barRows(bars: readonly LiveBar[]): number[] {
  const ends: number[] = [];
  return bars.map((bar) => {
    let row = ends.findIndex((end) => end <= bar.start);
    if (row < 0) {
      row = Math.min(ends.length, MOST_ROWS - 1);
    }
    ends[row] = bar.end;
    return row;
  });
}

// The middle panel: the clip's key moments in their lanes about a red now-line at `now`, past ones solid and future
// ones faded, other Phones' than `phone` thin grey ticks and bars at the lane's foot, a line for each of `phones` but
// `phone`, in their order, so each sits at one height all clip. Clicking a moment picks it, drawn in its own colour and explained at
// the panel's foot, and pauses playback. Zoom, by buttons or the wheel, stretches the lanes sideways about the red line,
// never repacking rows; dragging the lanes pauses and `seek`s the session's moment, and a still click still picks.
// It is `translated` unless its run was read as heard.
function Intestines({
  moments,
  sent,
  now,
  phone,
  phones,
  picked,
  pick,
  pause,
  seek,
  translated,
}: {
  readonly moments: readonly Moment[] | null;
  readonly sent: SentToPhone;
  readonly now: number;
  readonly phone: string;
  readonly phones: readonly PhoneToWatch[];
  readonly picked: Moment | null;
  readonly pick: (moment: Moment) => void;
  readonly pause: () => void;
  readonly seek: (session: number) => void;
  readonly translated: boolean;
}) {
  const lanes = useMemo(
    () =>
      LANES.map(({ lane, colour }) => {
        const toPhone = lane === "Sent to Phone";
        // Words heard are drawn as Hearing bars, not chips.
        const everyMoment = toPhone
          ? sent.moments
          : (moments ?? []).filter((moment) => moment.lane === lane && moment.live_line == null);
        const everyBar = toPhone ? sent.bars : lane === "Hearing" ? hearingBars(moments ?? []) : [];
        const inLane = everyMoment.filter((each) => isWatched(each, phone));
        const bars = everyBar.filter((each) => isWatched(each, phone));
        // Other Phones' bars, and their moments as bars of no length.
        const others: LiveBar[] = [
          ...everyBar.filter((each) => !isWatched(each, phone)),
          ...everyMoment
            .filter((each) => !isWatched(each, phone))
            .map((each) => ({ start: each.at, end: each.at, sends: [each], phone: each.phone as string })),
        ];
        const rowsOfBars = barRows(bars);
        const barRowCount = Math.max(0, ...rowsOfBars.map((row) => row + 1));
        const rows = packed(inLane);
        const chipRowCount = Math.max(0, ...rows.map(({ row }) => row + 1));
        // Every other Phone gets its line, empty or not, unless no other Phone has a mark in this lane.
        const greyLines = others.length > 0 ? phones.map((each) => each.name).filter((name) => name !== phone) : [];
        return { lane, colour, inLane, rows, bars, rowsOfBars, barRowCount, chipRowCount, others, greyLines };
      }),
    [moments, sent, phone, phones],
  );
  const [shownEitherSide, setShownEitherSide] = useState(SHOWN_EITHER_SIDE);
  const zoom = (by: number) => setShownEitherSide((shown) => Math.max(1, Math.min(30, shown * by)));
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
  }, [moments]);
  // A run from before the Intestines were kept has none either.
  if (!moments) {
    return (
      <section style={PANEL}>
        <p role="status">This run didn't keep its Intestines.</p>
      </section>
    );
  }
  // At the Recording's end the moment is endless; the lanes stay at the last moment kept.
  const at = Number.isFinite(now) ? now : Math.max(0, ...moments.map((moment) => moment.at));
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
        {lanes.map(({ lane, colour, inLane, rows, bars, rowsOfBars, barRowCount, chipRowCount, others, greyLines }) => (
          <div
            key={lane}
            style={{
              position: "relative",
              // A run read as heard has nothing to translate: its Translation lane is one thin row.
              height:
                lane === "Translation" && !translated
                  ? `${NAME_ROOM}em`
                  : `calc(${NAME_ROOM + 0.2}em + max(${ROW}em, ${(barRowCount + chipRowCount) * ROW}em + ${greyLines.length * (GREY_LINE + GREY_GAP)}px))`,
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
            {bars.map((bar, index) => {
              const left = x(bar.start);
              const right = x(bar.end);
              if (right < -5 || left > 105) {
                return null;
              }
              // Darker up to the now-line, pale after; its words and a click's explanation are the message sent by now.
              const done = Math.min(100, Math.max(0, ((at - bar.start) / (bar.end - bar.start)) * 100));
              const shownNow = bar.sends.findLast((send) => send.at <= at) ?? (bar.sends[0] as Moment);
              const words = bar.sends.findLast((send) => send.at <= at && send !== bar.ended) ?? bar.sends[0];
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
                    top: `${NAME_ROOM + (rowsOfBars[index] ?? 0) * ROW}em`,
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
                  {lane === "Hearing" ? `${bar.phone} heard: "${words?.label}"` : `${bar.phone} ${words?.label}`}
                </button>
              );
            })}
            {inLane.map((moment, index) => {
              const left = x(moment.at);
              const { row, next } = rows[index] as { readonly row: number; readonly next: number | undefined };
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
                    top: `${NAME_ROOM + (barRowCount + row) * ROW}em`,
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
            {others.map((other, index) => {
              const left = x(other.start);
              const right = x(other.end);
              if (right < -5 || left > 105) {
                return null;
              }
              const shownNow = other.sends.findLast((send) => send.at <= at) ?? (other.sends[0] as Moment);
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
                    top: `calc(${NAME_ROOM + (barRowCount + chipRowCount) * ROW + 0.1}em + ${greyLines.indexOf(other.phone) * (GREY_LINE + GREY_GAP)}px)`,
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
        ))}
      </div>
      <p
        style={{ margin: 0, padding: "0.5em", background: "#222", color: "#fff", fontSize: "0.85em", minHeight: "3em" }}
      >
        {picked === null
          ? "Click a moment to see what happened and why."
          : `${picked.at > at ? "Coming, not yet: " : ""}${picked.at.toFixed(1)} s · ${picked.lane} · ${picked.phone ?? "the whole session"}: ${picked.explanation}`}
      </p>
    </section>
  );
}

// The Answer key beside the screen, the line last begun by `at` (seconds of Phone 1's Recording, as the Answer key's
// times are) marked and scrolled to. Each speaker is a Source meeting's person, set apart from the app's
// Temporary voices ("Voice 1") by a label of their own, in italics.
function AnswerKey({ lines, at }: { readonly lines: readonly AnswerLine[]; readonly at: number }) {
  const current = lines.findLastIndex((line) => line.start_s <= at);
  const marked = useRef<HTMLLIElement>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls only when the line begun changes.
  useEffect(() => {
    // In braces: newer browsers' scrollIntoView returns a promise, which React would call as the effect's cleanup.
    marked.current?.scrollIntoView({ block: "nearest" });
  }, [current]);
  return (
    <section style={PANEL}>
      <h3>Answer key</h3>
      <ol style={{ listStyle: "none", padding: 0 }}>
        {lines.map((line, index) => (
          <li
            key={`${line.start_s}-${line.speaker}`}
            ref={index === current ? marked : undefined}
            style={{
              opacity: line.start_s <= at ? 1 : 0.5,
              background: index === current && at <= line.end_s ? "#e6f0ff" : undefined,
            }}
          >
            <em>True speaker {line.speaker}</em>: {line.words.map((word) => word.text).join(" ")}
          </li>
        ))}
      </ol>
    </section>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
