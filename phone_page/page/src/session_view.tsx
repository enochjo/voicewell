// What the Phone page shows of a session, its Bubbles and the notes among them, drawn from the place the pure piece gives. The Phone page draws
// it below its recorder's part, and the Benchmark's Viewer draws it as the Phone page did.
import { Fragment, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useClock } from "./clock";
import { PersonIcon } from "./icons";
import { scripted, type Timed, useCameIn, useLooped } from "./motion";
import { Calm } from "./parts";
import { grownFrom } from "./pop_up";
import {
  bubbleLook,
  circleLabel,
  feedShown,
  listeningLine,
  notTranslatedMark,
  type PlaceOf,
  speakerColour,
  speakingCue,
  voiceMark,
  voiceShown,
  wordsBeneath,
  wordsShown,
} from "./pure_piece";
import { MS_PER_SECOND, tokenNumber } from "./token_values";
import "./places.css";

/** @public
 * The feed of `place`: each Bubble and the notes, or the calm line while there are none; a Voice circle tapped goes to
 * `tapped` with its Bubble's number, which circleNamed names it by. A page that `glides` follows new words unless held.
 */
export function SessionView({
  place,
  tapped,
  glides,
}: {
  readonly place: PlaceOf<"in_session">;
  readonly tapped: ((bubble: number) => void) | null;
  readonly glides: boolean;
}) {
  // Words already there when the feed is first drawn, on opening or rejoining, were said before: they show whole.
  const firstDraw = useRef(true);
  useEffect(() => {
    firstDraw.current = false;
  }, []);
  const typesIn = !firstDraw.current;
  const held = useRef(false);
  held.current = place.naming !== null;
  useGliding(glides, held);
  const listening = listeningLine(place);
  return (
    <ol className="feed">
      {listening === null ? null : (
        <li className="listening">
          <Calm>{listening}</Calm>
        </li>
      )}
      {feedShown(place).map((item, index) => {
        if (item.kind === "note") {
          // A change of the session's languages, small, in the Bubble column between the Bubbles.
          return (
            <li key={`note-${index}`} className="note">
              {item.text}
            </li>
          );
        }
        const { bubble, opensRun } = item;
        const beneath = wordsBeneath(bubble);
        const cue = speakingCue(bubble);
        const mark = notTranslatedMark(bubble);
        const look = bubbleLook(place, bubble);
        const colour = speakerColour(bubble.voice);
        const round = voiceMark(place, bubble.voice);
        // Who said it: the Voice's circle in its Speaker colour, a dashed "?" while unnamed, the person with no voice yet.
        const looks = round.kind === "unnamed" ? "unnamed" : colour === null ? "" : `speaker-${colour}`;
        const circle = round.kind === "letter" ? round.letter : round.kind === "unnamed" ? "?" : <PersonIcon />;
        const key = round.kind === "letter" ? round.letter : round.kind;
        return (
          // A Bubble: who said it, once for a Voice's run, then its words typing in, each word kind marked, the Speaking
          // cue, the words heard beneath; what a correction just changed glows for a moment.
          <FeedItem
            key={bubble.id}
            rises={typesIn}
            continues={!opensRun}
            mark={
              !opensRun ? null : tapped === null || bubble.voice === 0 ? (
                <ShownMark key={key} looks={looks}>
                  {circle}
                </ShownMark>
              ) : (
                <TappedMark
                  key={key}
                  looks={looks}
                  label={circleLabel(place, bubble.voice)}
                  name={circleNamed(bubble.id)}
                  tapped={() => tapped(bubble.id)}
                >
                  {circle}
                </TappedMark>
              )
            }
          >
            <div className="bubble">
              {colour === null || !opensRun ? null : (
                <div className={`voice-name ${looks}`}>
                  {look.kind === "voice_corrected" ? (
                    <Corrected>{voiceShown(place, bubble.voice)}</Corrected>
                  ) : (
                    <span>{voiceShown(place, bubble.voice)}</span>
                  )}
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
                <SpeakingCue>
                  {bubble.translated.length > 0 ? " " : ""}
                  {cue}
                </SpeakingCue>
              )}
              {beneath === null ? null : (
                <div className="beneath">
                  <Words words={beneath} />
                </div>
              )}
              {mark === null ? null : <div className="not-translated">{mark}</div>}
            </div>
          </FeedItem>
        );
      })}
    </ol>
  );
}

// A new item rises plainly into its place, settling without passing it.
const RISES: Timed = { lasts: "--motion-rise", waits: [], eases: "snappy" };
// What an item already there when the feed is first drawn has to rise in: nothing.
const NOTHING = { current: null };

// A Voice's round mark, only shown; a new letter fades in where it stands.
function ShownMark({ looks, children }: { readonly looks: string; readonly children: ReactNode }) {
  const mark = useRef<HTMLSpanElement>(null);
  useCameIn(mark, FADES_FROM, FADES_IN);
  return (
    <span className={`mark ${looks}`} ref={mark}>
      {children}
    </span>
  );
}

/** The name a pop-up grows by from the Voice circle beside the Bubble numbered `bubble`. */
export function circleNamed(bubble: number): string {
  return `circle ${bubble}`;
}

// A Voice's round mark that names its Voice, `label`, tapped; a pop-up grows from it by `name`. A new letter fades in
// where it stands.
function TappedMark({
  looks,
  label,
  name,
  tapped,
  children,
}: {
  readonly looks: string;
  readonly label: string;
  readonly name: string;
  readonly tapped: () => void;
  readonly children: ReactNode;
}) {
  const mark = useRef<HTMLButtonElement>(null);
  useCameIn(mark, FADES_FROM, FADES_IN);
  return (
    <button
      type="button"
      className={`mark ${looks}`}
      aria-label={label}
      ref={mark}
      {...grownFrom(name)}
      onClick={tapped}
    >
      {children}
    </button>
  );
}

// What a correction just changed, or a new mark, fades in from, and how; what a correction changed glows a little longer.
const FADES_FROM = { opacity: "var(--fade-in-from)" };
const FADES_IN: Timed = { lasts: "--motion-fade-in", waits: [], eases: "slowing" };
const GLOWS: Timed = { lasts: "--motion-glow", waits: [], eases: "slowing" };

// A word or Voice name a correction just changed: it fades in where it stands, quickly, while it glows a little longer.
function Corrected({ children }: { readonly children: ReactNode }) {
  const changed = useRef<HTMLSpanElement>(null);
  const glow = useRef<HTMLSpanElement>(null);
  useCameIn(changed, FADES_FROM, FADES_IN);
  useCameIn(glow, { opacity: 1 }, GLOWS);
  return (
    <span className="corrected" ref={changed}>
      <span className="corrected-glow" ref={glow} aria-hidden="true" />
      <span className="corrected-words">{children}</span>
    </span>
  );
}

// How the Speaking cue pulses, over and over.
const PULSES: Timed = { lasts: "--motion-cue", waits: [], eases: "gently" };

// The Speaking cue, pulsing for as long as it shows.
function SpeakingCue({ children }: { readonly children: ReactNode }) {
  const cue = useRef<HTMLSpanElement>(null);
  useLooped(cue, PULSE, PULSES, true);
  return (
    <span className="speaking-cue" ref={cue}>
      {children}
    </span>
  );
}
// Dimmed halfway through, as a breath.
const PULSE: Keyframe[] = [{ opacity: 1 }, { opacity: "var(--cue-dim)" }, { opacity: 1 }];

/**
 * One item of the feed: its round `mark`, if any, in the mark column and itself in the Bubble column, rising in with a
 * short spring if it `rises` when first drawn; close under the item before when it `continues` a Voice's run.
 */
export function FeedItem({
  mark,
  rises = false,
  continues = false,
  children,
}: {
  readonly mark: ReactNode;
  readonly rises?: boolean;
  readonly continues?: boolean;
  readonly children: ReactNode;
}) {
  // Whether it rises is settled as it is first drawn, so an item already there never rises later.
  const item = useRef<HTMLLIElement>(null);
  useCameIn(rises ? item : NOTHING, { opacity: 0, transform: "translateY(var(--rise-from))" }, RISES);
  return (
    <li className={continues ? "feed-item continues" : "feed-item"} ref={item}>
      {mark ?? <span className="mark-space" />}
      <div className="feed-column">{children}</div>
    </li>
  );
}

// How near its end, in CSS pixels, a reader who scrolls is reading the newest words again; guessed.
const NEAR_THE_END = 60;
// How long after a touch, in seconds, a scroll is the reader's own rather than the glide's; guessed.
const TOUCH_SCROLLS_FOR = 1.2;
// The most one frame of the glide counts for, in seconds, so a page back from the background doesn't leap; guessed.
const LONGEST_FRAME = 0.1;

// A page that `glides` glides down to follow new words, or its foot, as it grows, unless its reader scrolled up to
// reread, or while it is `held`, as by the naming card. Scrolling back to the end follows again.
function useGliding(glides: boolean, held: { readonly current: boolean }) {
  const clock = useClock();
  // First drawn held, as when the page opens on the naming card, it stands at its end, as its reader had followed it.
  useLayoutEffect(() => {
    if (glides && held.current) {
      window.scrollTo(0, document.documentElement.scrollHeight);
    }
  }, []);
  useEffect(() => {
    if (!glides) {
      return;
    }
    let following = true;
    let stopGliding: (() => void) | null = null;
    let touchedAt = Number.NEGATIVE_INFINITY;
    let last = 0;
    const stop = () => {
      stopGliding?.();
      stopGliding = null;
    };
    const end = () => document.documentElement.scrollHeight - window.innerHeight;
    const glide = (now: number) => {
      const gap = end() - window.scrollY;
      if (gap < 1 || !following || held.current) {
        stop();
        return;
      }
      // Each frame closes the same share of the gap left, so it glides fast and slows into place; Reduce motion jumps.
      const settles = tokenNumber(document.documentElement, "--motion-glide") / MS_PER_SECOND;
      const share = settles === 0 ? 1 : 1 - Math.exp(-Math.min(now - last, LONGEST_FRAME) / settles);
      last = now;
      window.scrollTo(0, window.scrollY + Math.max(1, gap * share));
    };
    const grew = new ResizeObserver(() => {
      if (stopGliding === null) {
        last = clock.now();
        stopGliding = clock.frames(glide);
      }
    });
    grew.observe(document.body);
    const touched = () => {
      touchedAt = clock.now();
      stop();
    };
    // A scroll soon after a touch is the reader's, unless the glide is moving the page itself.
    const scrolled = () => {
      if (stopGliding === null && clock.now() - touchedAt < TOUCH_SCROLLS_FOR && !held.current) {
        following = end() - window.scrollY < NEAR_THE_END;
      }
    };
    window.addEventListener("touchstart", touched, { passive: true });
    window.addEventListener("touchmove", touched, { passive: true });
    window.addEventListener("wheel", touched, { passive: true });
    window.addEventListener("scroll", scrolled, { passive: true });
    return () => {
      stop();
      grew.disconnect();
      window.removeEventListener("touchstart", touched);
      window.removeEventListener("touchmove", touched);
      window.removeEventListener("wheel", touched);
      window.removeEventListener("scroll", scrolled);
    };
  }, [glides, held, clock]);
}

// `words`, each followed by one space but the last.
export function Words({ words }: { readonly words: readonly string[] }) {
  return words.join(" ");
}

// `words`, their new letters typing in quickly enough to keep up with a burst, or shown at once unless `typesIn`;
// letters a correction changed show at once, and the words at the places `corrected` glow as just corrected.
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
  const clock = useClock();
  useLayoutEffect(() => {
    const letterTime = tokenNumber(document.documentElement, "--motion-typing-letter") / MS_PER_SECOND;
    const from = typed.current.letters;
    if (letterTime === 0) {
      typed.current = { text, letters: text.length };
      redraw((count) => count + 1);
      return;
    }
    // Typing never trails what has arrived by more than the catch-up time, so a reader is never left waiting.
    const perSecond = Math.max(
      1 / letterTime,
      (text.length - from) / (tokenNumber(document.documentElement, "--motion-typing-catch-up") / MS_PER_SECOND),
    );
    return scripted(clock, Math.max(0, text.length - from) / perSecond, (through) => {
      typed.current = { text, letters: from + through * (text.length - from) };
      redraw((count) => count + 1);
    });
  }, [text, clock]);
  const shown = Math.ceil(typed.current.letters);
  if (corrected.length === 0) {
    return text.slice(0, shown);
  }
  let from = 0;
  return words.map((word, index) => {
    const start = from;
    from += word.length + 1;
    if (start >= shown) {
      return null;
    }
    const letters = word.slice(0, shown - start);
    return (
      <Fragment key={index}>
        {index === 0 ? "" : " "}
        {corrected.includes(index) ? <Corrected>{letters}</Corrected> : letters}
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
