// What everyone says in a session: each Bubble with its Voice's circle on its right, and the notes among them. The Benchmark's Viewer draws it too.
import { Fragment, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { type Arrival, FADES_IN, type Timed, useCameIn, usePulsing } from "../look/motion";
import { motionTime } from "../look/token_values";
import { PersonIcon } from "../parts/icons";
import { type BubbleShown, type ConversationPart, feedShown, listeningLine } from "../pure_piece/conversation";
import { useClock } from "../world/page_given";
import { Message, VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import "./conversation.css";

/** @public
 * `conversation`, or that Voicewell is listening while nothing has been said. A tap on a Voice's circle
 * calls `circleTapped` with the Bubble beside it. While that is null, no circle can be tapped.
 */
export function Conversation({
  conversation,
  circleTapped,
}: {
  readonly conversation: ConversationPart;
  readonly circleTapped: ((bubble: number) => void) | null;
}) {
  // Words already there when it is first drawn, on opening or rejoining, were said before: they show whole.
  const firstDraw = useRef(true);
  useEffect(() => {
    firstDraw.current = false;
  }, []);
  const justSaid = !firstDraw.current;
  const listening = listeningLine(conversation);
  return (
    <ol className="feed" {...markedAs("conversation")}>
      {listening === null ? null : (
        <li>
          <VoicewellsBubble rises>{listening}</VoicewellsBubble>
        </li>
      )}
      {feedShown(conversation).map((item, index) =>
        item.kind === "note" ? (
          <li key={`note-${index}`} className="note">
            <span className="note-words">{item.text}</span>
          </li>
        ) : (
          <Said
            key={item.bubble.id}
            bubble={item.bubble}
            opensRun={item.opensRun}
            justSaid={justSaid}
            circleTapped={circleTapped}
          />
        ),
      )}
    </ol>
  );
}

// `bubble`, its Voice's name and circle only where it `opensRun`. If `justSaid`, it rises in and its words type in.
function Said({
  bubble: { id, voice, runs, cue, beneath, notTranslated },
  opensRun,
  justSaid,
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
  readonly justSaid: boolean;
  readonly circleTapped: ((bubble: number) => void) | null;
}) {
  // Its Voice's colour. While unnamed, that is grey and a dashed "?"; with no voice yet, plain and a person.
  const look = voice === null ? "" : voice.letter === null ? "unnamed" : `speaker-${voice.colour}`;
  const circle = (
    <Circle
      // A new letter is a new circle, so it fades in.
      key={voice === null ? "person" : (voice.letter ?? "unnamed")}
      look={look}
      names={voice?.name ?? ""}
      tapped={circleTapped === null || voice === null ? null : () => circleTapped(id)}
    >
      {voice === null ? <PersonIcon /> : (voice.letter ?? "?")}
    </Circle>
  );
  return (
    <li className={opensRun ? "" : "continues"}>
      <Message
        circle={<div {...markedAs(`circle ${id}`)}>{opensRun ? circle : null}</div>}
        rises={justSaid}
        continues={!opensRun}
      >
        {voice === null || !opensRun ? null : (
          <div className={`speaker ${look}`}>
            {voice.corrected ? <Corrected>{voice.name}</Corrected> : <span>{voice.name}</span>}
          </div>
        )}
        {runs.map(({ kind, words, corrected }, at) => (
          <Fragment key={kind}>
            {at > 0 ? " " : ""}
            <span className={kind}>
              <Typed words={words} typesIn={justSaid} corrected={corrected} />
            </span>
          </Fragment>
        ))}
        {cue === null ? null : (
          <SpeakingCue>
            {runs[0]?.kind === "final" ? " " : ""}
            {cue}
          </SpeakingCue>
        )}
        {beneath === null ? null : <div className="beneath">{beneath}</div>}
        {notTranslated === null ? null : <div className="not-translated">{notTranslated}</div>}
      </Message>
    </li>
  );
}

// The circle of the Voice shown as `names`, a button to name it unless `tapped` is null.
function Circle({
  look,
  names,
  tapped,
  children,
}: {
  readonly look: string;
  readonly names: string;
  readonly tapped: (() => void) | null;
  readonly children: ReactNode;
}) {
  const circle = useRef<HTMLElement | null>(null);
  const drawn = (element: HTMLElement | null) => {
    circle.current = element;
  };
  useCameIn(circle, FADES_IN);
  return tapped === null ? (
    <span className={`circle ${look}`} ref={drawn}>
      {children}
    </span>
  ) : (
    <button type="button" className={`circle ${look}`} aria-label={`Name ${names}`} onClick={tapped} ref={drawn}>
      {children}
    </button>
  );
}

const GLOWS: Arrival = { from: { opacity: 1 }, lasts: "--motion-glow", eases: "slowing" };

// A word or Voice name a correction just changed. It fades in quickly, and glows a little longer.
function Corrected({ children }: { readonly children: ReactNode }) {
  const changed = useRef<HTMLSpanElement>(null);
  const glow = useRef<HTMLSpanElement>(null);
  useCameIn(changed, FADES_IN);
  useCameIn(glow, GLOWS);
  return (
    <span className="corrected" ref={changed}>
      <span className="corrected-glow" ref={glow} aria-hidden="true" />
      <span className="corrected-words">{children}</span>
    </span>
  );
}

const PULSES: Timed = { lasts: "--motion-cue", eases: "gently" };

// The Speaking cue, pulsing for as long as it shows.
function SpeakingCue({ children }: { readonly children: ReactNode }) {
  const cue = useRef<HTMLSpanElement>(null);
  usePulsing(cue, "var(--cue-dim)", PULSES, true);
  return (
    <span className="speaking-cue" ref={cue}>
      {children}
    </span>
  );
}

// `words`, typing in as they come, or first shown whole unless `typesIn`. New words in place of old ones show as far as
// the old had typed. Those at the places `corrected` glow.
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
    typed.current = { text, letters: Math.min(typed.current.letters, text.length) };
  }
  const [, redraw] = useState(0);
  const clock = useClock();
  useLayoutEffect(() => {
    const letterTime = motionTime("--motion-typing-letter");
    const from = typed.current.letters;
    if (letterTime === 0) {
      typed.current = { text, letters: text.length };
      redraw((count) => count + 1);
      return;
    }
    // Fast enough that a burst has typed in within the catch-up time.
    const perSecond = Math.max(1 / letterTime, (text.length - from) / motionTime("--motion-typing-catch-up"));
    const start = clock.now();
    const stop = clock.frames((now) => {
      const letters = Math.min(text.length, from + (now - start) * perSecond);
      typed.current = { text, letters };
      redraw((count) => count + 1);
      if (letters === text.length) {
        stop();
      }
    });
    return stop;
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
