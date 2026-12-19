// What the Phone page shows of a session, its Bubbles and the notes among them, drawn from the screen the pure piece gives. The Phone page draws
// it below its recorder's part, and the Benchmark's Viewer draws it as the Phone page did.
import {
  Fragment,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { PersonIcon } from "./icons";
import { Calm } from "./parts";
import {
  bubbleLook,
  feedShown,
  listeningLine,
  notTranslatedMark,
  type Screen,
  speakerColour,
  speakingCue,
  voiceMark,
  voiceShown,
  wordsBeneath,
  wordsShown,
} from "./pure_piece";
import { tokenNumber } from "./token_values";
import "./screens.css";

/**
 * The feed of `screen` on one grid of marks and Bubbles: `first`, then each Bubble and the notes, or a Guest's calm
 * line; a Bubble tapped goes to `tapped` with its element. A page that `glides` follows new words unless held.
 */
export function SessionView({
  screen,
  tapped,
  first,
  glides,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly tapped: ((bubble: number, from: HTMLElement) => void) | null;
  readonly first: ReactNode;
  readonly glides: boolean;
}) {
  // Words already there when the feed is first drawn, on opening or rejoining, were said before: they show whole.
  const firstDraw = useRef(true);
  useEffect(() => {
    firstDraw.current = false;
  }, []);
  const typesIn = !firstDraw.current;
  const feed = useRef<HTMLOListElement>(null);
  const held = useRef(false);
  held.current = screen.naming !== null;
  useGliding(glides ? feed : null, held);
  const listening = listeningLine(screen);
  return (
    <ol className="feed" ref={feed}>
      {first}
      {listening === null ? null : (
        <li className="listening">
          <Calm>{listening}</Calm>
        </li>
      )}
      {feedShown(screen).map((item, place) => {
        if (item.kind === "note") {
          // A change of the session's languages, small, in the Bubble column between the Bubbles.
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
        const round = voiceMark(screen, bubble.voice);
        return (
          // A Bubble: who said it in their Speaker colour, then its words typing in, each word kind marked, the Speaking cue,
          // the words heard beneath; what a correction just changed glows for a moment.
          <FeedItem
            key={bubble.id}
            rises={typesIn}
            mark={
              <span
                key={round.kind === "letter" ? round.letter : "person"}
                className={colour === null ? "mark" : `mark speaker-${colour}`}
              >
                {round.kind === "letter" ? round.letter : <PersonIcon />}
              </span>
            }
          >
            <div className="bubble" {...(tapped === null ? {} : tappable((from) => tapped(bubble.id, from)))}>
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
            </div>
          </FeedItem>
        );
      })}
    </ol>
  );
}

/**
 * One item of the feed: its round `mark` in the mark column and itself in the Bubble column, rising in with a short
 * spring if it `rises` when first drawn.
 */
export function FeedItem({
  mark,
  rises = false,
  children,
}: {
  readonly mark: ReactNode;
  readonly rises?: boolean;
  readonly children: ReactNode;
}) {
  // Whether it rises is settled as it is first drawn, so an item already there never rises later.
  const [rising] = useState(rises);
  return (
    <li className={rising ? "feed-item rises" : "feed-item"}>
      {mark}
      <div className="feed-column">{children}</div>
    </li>
  );
}

// How far from the end of the page, in pixels, a reader who scrolls counts as reading the newest words again. Guessed.
const NEAR_THE_END = 60;
// How long after a touch, in milliseconds, a scroll is the reader's own rather than the glide's. Guessed.
const TOUCH_SCROLLS_FOR = 1200;
// The most milliseconds one frame of the glide counts for, so a page back from the background doesn't leap. Guessed.
const LONGEST_FRAME = 100;

// The page glides down to follow new words as `feed` grows, unless its reader scrolled up to reread, or while it is
// `held`, as by the naming card. Scrolling back to the end follows again. None for a null `feed`.
function useGliding(feed: { readonly current: HTMLElement | null } | null, held: { readonly current: boolean }) {
  useEffect(() => {
    if (feed === null || feed.current === null) {
      return;
    }
    let following = true;
    let frame = 0;
    let touchedAt = Number.NEGATIVE_INFINITY;
    let last = 0;
    const end = () => document.documentElement.scrollHeight - window.innerHeight;
    const glide = (now: number) => {
      const gap = end() - window.scrollY;
      if (gap < 1 || !following || held.current) {
        frame = 0;
        return;
      }
      // Each frame closes the same share of the gap left, so it glides fast and slows into place; Reduce motion jumps.
      const settles = tokenNumber(document.documentElement, "--motion-glide");
      const share = settles === 0 ? 1 : 1 - Math.exp(-Math.min(now - last, LONGEST_FRAME) / settles);
      last = now;
      window.scrollTo(0, window.scrollY + Math.max(1, gap * share));
      frame = requestAnimationFrame(glide);
    };
    const grew = new ResizeObserver(() => {
      if (frame === 0) {
        last = performance.now();
        frame = requestAnimationFrame(glide);
      }
    });
    grew.observe(feed.current);
    const touched = () => {
      touchedAt = performance.now();
      cancelAnimationFrame(frame);
      frame = 0;
    };
    // A scroll soon after a touch is the reader's, unless the glide is moving the page itself.
    const scrolled = () => {
      if (frame === 0 && performance.now() - touchedAt < TOUCH_SCROLLS_FOR && !held.current) {
        following = end() - window.scrollY < NEAR_THE_END;
      }
    };
    window.addEventListener("touchstart", touched, { passive: true });
    window.addEventListener("touchmove", touched, { passive: true });
    window.addEventListener("wheel", touched, { passive: true });
    window.addEventListener("scroll", scrolled, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      grew.disconnect();
      window.removeEventListener("touchstart", touched);
      window.removeEventListener("touchmove", touched);
      window.removeEventListener("wheel", touched);
      window.removeEventListener("scroll", scrolled);
    };
  }, [feed, held]);
}

// What makes a Bubble tappable, by touch or from a keyboard, doing `tap`.
function tappable(tap: (element: HTMLElement) => void) {
  return {
    role: "button",
    tabIndex: 0,
    onClick: (event: MouseEvent<HTMLElement>) => tap(event.currentTarget),
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
      if (event.key === "Enter" || event.key === " ") {
        tap(event.currentTarget);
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
    const letterTime = tokenNumber(document.documentElement, "--motion-typing-letter") / 1000;
    const from = typed.current.letters;
    if (letterTime === 0) {
      typed.current = { text, letters: text.length };
      redraw((count) => count + 1);
      return;
    }
    // Typing never trails what has arrived by more than the catch-up time, so a reader is never left waiting.
    const perSecond = Math.max(
      1 / letterTime,
      (text.length - from) / (tokenNumber(document.documentElement, "--motion-typing-catch-up") / 1000),
    );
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
