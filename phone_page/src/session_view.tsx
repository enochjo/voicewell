// What the Phone page shows of a session, its Bubbles and the notes among them, drawn from the screen the pure piece gives. The Phone page draws
// it below its recorder's part, and the Benchmark's Viewer draws it as the Phone page did.
import { Fragment, type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  bubbleLook,
  feedShown,
  notTranslatedMark,
  type Screen,
  speakerColour,
  speakingCue,
  voiceShown,
  wordsBeneath,
  wordsShown,
} from "./pure_piece";
import "./screens.css";

/** The feed of `screen`; each Bubble tapped is handed to `tapped` by its id, or to none, on a page that only shows. */
export function SessionView({
  screen,
  tapped,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly tapped: ((bubble: number) => void) | null;
}) {
  // Words already there when the feed is first drawn, on opening or rejoining, were said before: they show whole.
  const firstDraw = useRef(true);
  useEffect(() => {
    firstDraw.current = false;
  }, []);
  const typesIn = !firstDraw.current;
  return (
    <ol className="feed">
      {feedShown(screen).map((item, place) => {
        if (item.kind === "note") {
          // A change of the session's languages, small and centred between the Bubbles.
          return (
            <li key={`note-${place}`} className="note">
              {item.text}
            </li>
          );
        }
        const bubble = item.bubble;
        const beneath = wordsBeneath(bubble);
        const cue = speakingCue(bubble);
        const mark = notTranslatedMark(bubble);
        const look = bubbleLook(screen, bubble);
        const colour = speakerColour(bubble.voice);
        return (
          // A Bubble shows who said it in their Speaker colour, then types in its words in the Target language, each
          // word kind with its own mark, then translated the Speaking cue while more may show, and the words heard
          // behind its translation, already read, in small text beneath; it shows no voice until its first Saved line.
          // What a correction just changed, its voice or some of its words, glows for a moment.
          <li key={bubble.id} className="bubble" {...(tapped === null ? {} : tappable(() => tapped(bubble.id)))}>
            {colour === null ? null : (
              <div className={`voice-name speaker-${colour}`}>
                <span className={look.kind === "voice_corrected" ? "corrected" : undefined}>
                  {voiceShown(screen, bubble.voice)}
                </span>
              </div>
            )}
            {wordsShown(bubble).map((run, at) => (
              <Fragment key={run.kind}>
                {at > 0 ? " " : ""}
                <span className={run.kind}>
                  <Typed
                    words={run.words}
                    typesIn={typesIn}
                    corrected={
                      look.kind !== "words_corrected" ? [] : run.kind === "final" ? look.translated : look.spoken
                    }
                  />
                </span>
              </Fragment>
            ))}
            {cue === null ? null : (
              <span className="speaking-cue">
                {bubble.translated.length > 0 ? " " : ""}
                {cue}
              </span>
            )}
            {beneath === null ? null : (
              <div className="beneath">
                <Words words={beneath} />
              </div>
            )}
            {mark === null ? null : <div className="not-translated">{mark}</div>}
          </li>
        );
      })}
    </ol>
  );
}

// What makes a Bubble tappable, by touch or from a keyboard, doing `tap`.
function tappable(tap: () => void) {
  return {
    role: "button",
    tabIndex: 0,
    onClick: tap,
    onKeyDown: (event: KeyboardEvent) => {
      if (event.key === "Enter" || event.key === " ") {
        tap();
      }
    },
  } as const;
}

// `words`, each followed by one space but the last.
export function Words({ words }: { readonly words: readonly string[] }) {
  return words.join(" ");
}

// `words`, each followed by one space but the last, their new letters typing themselves in quickly enough to keep
// up with a burst, or all of them shown at once unless `typesIn`; letters a correction changed show at once, and the
// words at the places `corrected` glow as just corrected.
function Typed({
  words,
  typesIn,
  corrected,
}: {
  readonly words: readonly string[];
  readonly typesIn: boolean;
  readonly corrected: readonly number[];
}) {
  const text = words.join(" ");
  const typed = useRef({ text, letters: typesIn ? 0 : text.length });
  if (typed.current.text !== text) {
    typed.current = { text, letters: lettersKept(typed.current.text, typed.current.letters, text) };
  }
  const [, redraw] = useState(0);
  useLayoutEffect(() => {
    const letterTime = motionSeconds("--motion-typing-letter");
    const from = typed.current.letters;
    if (letterTime === 0) {
      typed.current = { text, letters: text.length };
      redraw((count) => count + 1);
      return;
    }
    // Typing never trails what has arrived by more than the catch-up time, so a reader is never left waiting.
    const perSecond = Math.max(1 / letterTime, (text.length - from) / motionSeconds("--motion-typing-catch-up"));
    const startedAt = performance.now();
    let frame = requestAnimationFrame(function type(now) {
      const letters = Math.min(text.length, from + (Math.max(0, now - startedAt) / 1000) * perSecond);
      typed.current = { text, letters };
      redraw((count) => count + 1);
      if (letters < text.length) {
        frame = requestAnimationFrame(type);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [text]);
  const shown = Math.ceil(typed.current.letters);
  if (corrected.length === 0) {
    return text.slice(0, shown);
  }
  let from = 0;
  return words.map((word, place) => {
    const start = from;
    from += word.length + 1;
    if (start >= shown) {
      return null;
    }
    const letters = word.slice(0, shown - start);
    return (
      <Fragment key={place}>
        {place === 0 ? "" : " "}
        {corrected.includes(place) ? <span className="corrected">{letters}</span> : letters}
      </Fragment>
    );
  });
}

// How many letters of `after` show at once, `before` having shown `letters` of its own: those typed stay, a word a
// correction changed shows whole once typing reached it, and new words after it still type in.
function lettersKept(before: string, letters: number, after: string): number {
  let same = 0;
  while (same < before.length && same < after.length && before[same] === after[same]) {
    same += 1;
  }
  if (letters <= same) {
    return letters;
  }
  let sameAtEnd = 0;
  while (
    sameAtEnd < before.length - same &&
    sameAtEnd < after.length - same &&
    before[before.length - 1 - sameAtEnd] === after[after.length - 1 - sameAtEnd]
  ) {
    sameAtEnd += 1;
  }
  if (letters > before.length - sameAtEnd) {
    return letters + after.length - before.length;
  }
  const wordEnd = after.indexOf(" ", Math.min(letters, after.length));
  return wordEnd === -1 ? after.length : wordEnd;
}

// The motion token `name`, in seconds, as the phone's settings leave it.
function motionSeconds(name: string): number {
  return Number.parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name));
}
