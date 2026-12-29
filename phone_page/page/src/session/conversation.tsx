import { type ReactNode, type RefObject, useRef } from "react";
import { type BubbleShown, CORRECTED_SHOWN_FOR_SECONDS, type ConversationShown } from "../core/conversation";
import type { Told } from "../core/happening";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useTimedSince } from "../look/hooks/last_drawn";
import { RISING, type Whether } from "../look/hooks/looks";
import { type Stands, useSent } from "../look/hooks/sent";
import { FADES_IN, FOLDS, GIVES_WAY, timed, timedAfter } from "../look/motion";
import { PersonIcon } from "../parts/icons";
import { Under } from "../parts/under";
import { useComingLater } from "./hooks/coming";
import { useSessionMotions } from "./hooks/session_motions";
import { useSlides } from "./hooks/slides";
import { useTapped } from "./hooks/tapped";
import { useWhileDrawn } from "./hooks/while_it_stands";
import { Message, VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import { Words } from "./words";
import "./conversation.css";

export function Conversation({
  conversation: { listening, feed: said, originalsShown },
  bubbleTapped,
  circleTapped,
}: {
  readonly conversation: ConversationShown;
  readonly bubbleTapped: (bubble: BubbleShown["id"]) => Told;
  readonly circleTapped: ((bubble: BubbleShown["id"]) => Told) | null;
}) {
  const { movesPastTheTab } = useSessionMotions().tab;
  const feed = useRef<HTMLOListElement>(null);
  useWhileDrawn(movesPastTheTab, feed);
  const comes = useComingLater();
  const folds = useTimedSince(originalsShown, (before) => (before === originalsShown ? null : FOLDS));
  useSent(() => (folds === null ? [] : standingIn(feed)), folds, null);
  return (
    <ol className="feed" ref={feed} {...markedAs("conversation")}>
      {listening === null ? null : (
        <li>
          <VoicewellsBubble comes={RISING}>{listening}</VoicewellsBubble>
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
            comes={comes}
            bubbleTapped={bubbleTapped}
            circleTapped={circleTapped}
          />
        ),
      )}
    </ol>
  );
}

function standingIn(feed: RefObject<HTMLElement | null>): readonly Stands[] {
  const screen = document.documentElement.clientHeight;
  return [...(feed.current?.querySelectorAll<HTMLElement>(":scope > *") ?? [])]
    .filter((part) => {
      const { top, bottom } = part.getBoundingClientRect();
      return bottom > -screen && top < 2 * screen;
    })
    .map((part) => ({ part, line: "top", cuts: null }));
}

function Said({
  bubble,
  opensRun,
  comes,
  bubbleTapped,
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
  readonly comes: Whether;
  readonly bubbleTapped: (bubble: BubbleShown["id"]) => Told;
  readonly circleTapped: ((bubble: BubbleShown["id"]) => Told) | null;
}) {
  const { id, voice, words, unfinished, original, notCaptioned } = bubble;
  const { whose, look } = drawnFor(voice);
  const drawn = useRef<HTMLDivElement>(null);
  useTapped(drawn, original === null ? null : () => bubbleTapped(id));
  useSlides(drawn, FOLDS, original?.shown ?? false);
  return (
    <li className={opensRun ? look : `continues ${look}`}>
      <Message
        circle={
          <div {...markedAs(`circle ${id}`)}>
            {opensRun ? <VoicesCircle bubble={bubble} circleTapped={circleTapped} /> : null}
          </div>
        }
        comes={comes}
        run={opensRun ? "opens" : "continues"}
        whose={whose}
        bubble={drawn}
      >
        {voice === null || !opensRun ? null : <Speaker voice={voice} />}
        <Words says={{ words, unfinished }} original={original === null ? null : original.shown} comes={comes} />
        {original === null ? null : (
          <Under open={original.shown} folds={FOLDS} foldedAway={null}>
            <Original shown={original.shown}>{original.words}</Original>
          </Under>
        )}
        {notCaptioned === null ? null : (
          <div className="not-captioned" {...markedAs("not captioned")}>
            {notCaptioned}
          </div>
        )}
      </Message>
    </li>
  );
}

const COMES_ONCE_OPEN = timedAfter({ waits: "--motion-original-waits", lasts: "--motion-take-over" }, "--ease-gently");

function Original({ shown, children }: { readonly shown: boolean; readonly children: string }) {
  const original = useRef<HTMLDivElement>(null);
  useChanged(original, { look: "opacity", ...(shown ? COMES_ONCE_OPEN : GIVES_WAY), there: null }, shown);
  return (
    <div className={shown ? "original" : "original away"} ref={original}>
      {children}
    </div>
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
  return (
    <div className="speaker" {...markedAs("speaker")}>
      {corrected ? <Corrected>{name}</Corrected> : <span>{name}</span>}
    </div>
  );
}

function VoicesCircle({
  bubble: { id, voice },
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly circleTapped: ((bubble: BubbleShown["id"]) => Told) | null;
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

interface CircleNames {
  readonly name: string;
  readonly tapped: () => Told;
}

function Circle({ names, children }: { readonly names: CircleNames | null; readonly children: ReactNode }) {
  return names === null ? <PlainCircle>{children}</PlainCircle> : <NamingCircle names={names}>{children}</NamingCircle>;
}

function PlainCircle({ children }: { readonly children: ReactNode }) {
  const circle = useRef<HTMLSpanElement>(null);
  useCameIn(circle, FADES_IN, RISING);
  return (
    <span className="circle" ref={circle}>
      {children}
    </span>
  );
}

function NamingCircle({
  names: { name, tapped },
  children,
}: {
  readonly names: CircleNames;
  readonly children: ReactNode;
}) {
  const circle = useRef<HTMLButtonElement>(null);
  useCameIn(circle, FADES_IN, RISING);
  return (
    <button type="button" className="circle" aria-label={`Name ${name}`} onClick={tapped} ref={circle}>
      {children}
    </button>
  );
}

const GLOWS: Arrival = { from: { opacity: 1 }, ...timed(CORRECTED_SHOWN_FOR_SECONDS, "--ease-slowing") };

function Corrected({ children }: { readonly children: ReactNode }) {
  const changed = useRef<HTMLSpanElement>(null);
  const glow = useRef<HTMLSpanElement>(null);
  useCameIn(changed, FADES_IN, RISING);
  useCameIn(glow, GLOWS, RISING);
  return (
    <span className="corrected" ref={changed}>
      <span className="corrected-glow" ref={glow} aria-hidden="true" />
      <span className="corrected-words">{children}</span>
    </span>
  );
}
