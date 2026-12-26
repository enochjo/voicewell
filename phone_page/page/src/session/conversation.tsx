import { Fragment, type ReactNode, useRef } from "react";
import { type BubbleShown, CORRECTED_SHOWN_FOR_SECONDS, type ConversationShown } from "../core/conversation";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { FADES_IN, timed } from "../look/motion";
import { motionTime } from "../look/token_values";
import { PersonIcon } from "../parts/icons";
import { clock } from "../world/clock";
import { movesPastTheTab } from "./beside_the_tab";
import { useDrawnBefore } from "./hooks/drawn_before";
import { type Stretch, useTyped } from "./hooks/typed";
import { useWhileItStands } from "./hooks/while_it_stands";
import { Message, VoicewellsBubble } from "./message";
import { pulsing } from "./pulsing";
import { markedAs } from "./session_parts";
import "./conversation.css";

export function Conversation({
  conversation: { listening, feed: said },
  circleTapped,
}: {
  readonly conversation: ConversationShown;
  readonly circleTapped: ((bubble: number) => void) | null;
}) {
  const feed = useRef<HTMLOListElement>(null);
  useWhileItStands(movesPastTheTab, feed, true);
  const justSaid = useDrawnBefore();
  return (
    <ol className="feed" ref={feed} {...markedAs("conversation")}>
      {listening === null ? null : (
        <li>
          <VoicewellsBubble rises={true}>{listening}</VoicewellsBubble>
        </li>
      )}
      {said.map((item) =>
        item.kind === "note" ? (
          <li key={`note-${item.id}`} className="note">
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

function Said({
  bubble,
  opensRun,
  justSaid,
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
  readonly justSaid: boolean;
  readonly circleTapped: ((bubble: number) => void) | null;
}) {
  const { id, voice, runs, cue, beneath, notTranslated } = bubble;
  const { whose, look } = drawnFor(voice);
  return (
    <li className={opensRun ? look : `continues ${look}`}>
      <Message
        circle={
          <div {...markedAs(`circle ${id}`)}>
            {opensRun ? <VoicesCircle bubble={bubble} circleTapped={circleTapped} /> : null}
          </div>
        }
        rises={justSaid}
        continues={!opensRun}
        whose={whose}
        bubble={null}
      >
        {voice === null || !opensRun ? null : <Speaker voice={voice} />}
        <Typed runs={runs} typesIn={justSaid} />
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

function drawnFor(voice: BubbleShown["voice"]): {
  readonly whose: "named" | "unidentified";
  readonly look: string;
} {
  if (voice === null) {
    return { whose: "unidentified", look: "" };
  }
  return voice.named === null
    ? { whose: "unidentified", look: "unnamed" }
    : { whose: "named", look: `speaker-${voice.named.colour}` };
}

function Speaker({ voice: { name, corrected } }: { readonly voice: NonNullable<BubbleShown["voice"]> }) {
  return <div className="speaker">{corrected ? <Corrected>{name}</Corrected> : <span>{name}</span>}</div>;
}

function VoicesCircle({
  bubble: { id, voice },
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly circleTapped: ((bubble: number) => void) | null;
}) {
  if (voice === null) {
    return (
      <Circle key="person" names={null}>
        <PersonIcon />
      </Circle>
    );
  }
  return (
    <Circle
      key={voice.named?.letter ?? "unnamed"}
      names={circleTapped === null ? null : { name: voice.name, tapped: () => circleTapped(id) }}
    >
      {voice.named?.letter ?? "?"}
    </Circle>
  );
}

function Circle({
  names,
  children,
}: {
  readonly names: { readonly name: string; readonly tapped: () => void } | null;
  readonly children: ReactNode;
}) {
  const circle = useRef<HTMLElement | null>(null);
  const drawn = (element: HTMLElement | null) => {
    circle.current = element;
  };
  useCameIn(circle, FADES_IN);
  return names === null ? (
    <span className="circle" ref={drawn}>
      {children}
    </span>
  ) : (
    <button type="button" className="circle" aria-label={`Name ${names.name}`} onClick={names.tapped} ref={drawn}>
      {children}
    </button>
  );
}

const GLOWS: Arrival = { from: { opacity: 1 }, ...timed(CORRECTED_SHOWN_FOR_SECONDS, "--ease-slowing") };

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

const pulses = pulsing("var(--cue-dim)", timed("--motion-cue", "--ease-gently"));

function SpeakingCue({ children }: { readonly children: ReactNode }) {
  const cue = useRef<HTMLSpanElement>(null);
  useWhileItStands(pulses, cue, true);
  return (
    <span className="speaking-cue" ref={cue}>
      {children}
    </span>
  );
}

function Typed({ runs, typesIn }: { readonly runs: BubbleShown["runs"]; readonly typesIn: boolean }) {
  const texts = runs.map(({ words }) => words.join(" "));
  const shown = useTyped(texts.join(" "), typesIn, typing);
  return runs.map(({ kind, words, corrected }, at) => {
    const before = texts.slice(0, at).reduce((past, text) => past + text.length + 1, 0);
    return (
      <Fragment key={kind}>
        {at > 0 ? " " : ""}
        <span className={kind}>
          <Run words={words} shown={Math.max(0, shown - before)} corrected={corrected} />
        </span>
      </Fragment>
    );
  });
}

function Run({
  words,
  shown,
  corrected,
}: {
  readonly words: readonly string[];
  readonly shown: number;
  readonly corrected: readonly number[];
}) {
  const text = words.join(" ");
  if (corrected.length === 0) {
    return text.slice(0, shown);
  }
  const startOf = (at: number) => words.slice(0, at).reduce((past, word) => past + word.length + 1, 0);
  let drawnTo = 0;
  const marked = corrected.flatMap((at) => {
    const start = startOf(at);
    if (start >= shown) {
      return [];
    }
    const end = Math.min(shown, startOf(at + 1) - 1);
    const before = text.slice(drawnTo, start);
    drawnTo = end;
    return [
      <Fragment key={at}>
        {before}
        <Corrected>{text.slice(start, end)}</Corrected>
      </Fragment>,
    ];
  });
  return (
    <>
      {marked}
      {text.slice(drawnTo, shown)}
    </>
  );
}

function typing({ from, to }: Stretch, typed: (letters: number) => void): () => void {
  const letterTime = motionTime("--motion-typing-letter");
  if (letterTime === 0) {
    typed(to);
    return () => undefined;
  }
  const perSecond = Math.max(1 / letterTime, (to - from) / motionTime("--motion-typing-catch-up"));
  const start = clock.now();
  const stop = clock.frames((now) => {
    const letters = Math.min(to, from + (now - start) * perSecond);
    typed(letters);
    if (letters === to) {
      stop();
    }
  });
  return stop;
}
