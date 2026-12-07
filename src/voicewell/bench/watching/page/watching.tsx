// The Watching page (ADR 158, ADR 159): lists the Test clips of the newest Bench run of each language, then plays a
// Phone's Recording beside the real Phone page's screen, fed each message that Phone received at its moment in that run. Built
// apart from the Phone page, so it never ships with the Front desk.
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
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
interface Watched {
  readonly scenario: string;
  readonly name: string;
  readonly phones: readonly PhoneToWatch[];
  readonly answer_key: readonly AnswerLine[];
  // Each Measure said in a sentence, as the Bench run scored this clip.
  readonly measures: readonly string[];
}
// The newest Bench run of a language that kept its screens: when it started, its branch, and each Test clip it played.
interface SavedRun {
  readonly started: string;
  readonly branch: string;
  readonly clips: readonly Watched[];
}
type Language = "english" | "korean";
const LANGUAGES: readonly { readonly language: Language; readonly said: string; readonly run: string }[] = [
  { language: "english", said: "", run: "scripts/bench" },
  { language: "korean", said: " in Korean", run: "scripts/bench --translate" },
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

function Page() {
  const [runs, setRuns] = useState<Readonly<Record<Language, SavedRun | null>> | null>(null);
  const [chosen, setChosen] = useState<{ readonly language: Language; readonly watched: Watched } | null>(null);
  useEffect(() => {
    void fetch("/runs")
      .then((response) => response.json())
      .then(setRuns);
  }, []);
  return (
    <main style={{ fontFamily: "system-ui", display: "flex", gap: "2em" }}>
      {/* A fixed width, so a long run heading wraps instead of pushing the clip aside. */}
      <nav style={{ flex: "0 0 16em" }}>
        {LANGUAGES.map(({ language, said, run }) => {
          const saved = runs?.[language];
          if (saved === undefined) {
            return null;
          }
          if (saved === null) {
            return <p key={language}>No {run} run has kept its screens yet.</p>;
          }
          const scenarios = [...new Set(saved.clips.map((clip) => clip.scenario))];
          return (
            <section key={language}>
              <p>
                From {run} on {saved.branch}, {saved.started}:
              </p>
              {scenarios.map((scenario) => (
                <section key={scenario}>
                  <h2>{scenario}</h2>
                  <ul>
                    {saved.clips
                      .filter((clip) => clip.scenario === scenario)
                      .map((clip) => (
                        <li key={clip.name}>
                          <button type="button" onClick={() => setChosen({ language, watched: clip })}>
                            {clip.name}
                            {said}
                          </button>
                        </li>
                      ))}
                  </ul>
                </section>
              ))}
            </section>
          );
        })}
      </nav>
      <section style={{ flex: 1 }}>
        {chosen === null ? (
          <p>Pick a Test clip to watch it as its Bench run played it.</p>
        ) : (
          <Watching
            key={`${chosen.language} ${chosen.watched.name}`}
            language={chosen.language}
            watched={chosen.watched}
          />
        )}
      </section>
    </main>
  );
}

function Watching({ language, watched }: { readonly language: Language; readonly watched: Watched }) {
  // Phone 1 first. One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const [chosen, setChosen] = useState(0);
  const phone = watched.phones[chosen] as PhoneToWatch;
  const shown = useMemo(() => watched.phones.map((each) => screens(each.received)), [watched]);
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
  const screen = screenAt(shown[chosen] ?? [], moment);
  const beforeTap = recordingAt(phone, moment) < 0;
  return (
    <>
      <h2>
        {watched.name},{" "}
        <select value={chosen} onChange={(event) => choose(Number(event.target.value))}>
          {watched.phones.map((each, number) => (
            <option key={each.name} value={number}>
              {each.name}
            </option>
          ))}
        </select>
      </h2>
      <ul>
        {watched.measures.map((said) => (
          <li key={said}>{said}</li>
        ))}
      </ul>
      {/* biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions. */}
      <audio ref={audio} controls src={`/recordings/${language}/${watched.name}/${phone.name}`} />
      {beforeTap ? (
        <p role="status">
          {phone.name} hadn't started recording yet at this moment; its Recording starts when it tapped, about{" "}
          {Math.round(sessionAt(phone, 0) - moment)} seconds later.
        </p>
      ) : null}
      <div style={{ display: "flex", gap: "1em", alignItems: "flex-start" }}>
        <div style={{ flex: 1, maxWidth: "24em", border: "1px solid #ccc", padding: "0.5em" }}>
          {screen.kind === "in_session" ? <SessionView screen={screen} reducedMotion={false} /> : null}
        </div>
        <AnswerKey lines={watched.answer_key} at={recordingAt(watched.phones[0] as PhoneToWatch, moment)} />
      </div>
    </>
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
    <section style={{ flex: 1, maxWidth: "24em", maxHeight: "60vh", overflowY: "auto" }}>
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
