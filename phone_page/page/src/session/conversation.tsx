import { type ReactNode, useRef } from "react";
import { type BubbleShown, CORRECTED_SHOWN_FOR_SECONDS, type ConversationShown } from "../core/conversation";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { FADES_IN, FOLDS, GIVES_WAY, timed, timedAfter } from "../look/motion";
import { PersonIcon } from "../parts/icons";
import { Under } from "../parts/under";
import { movesPastTheTab } from "./beside_the_tab";
import { useDrawnBefore } from "./hooks/drawn_before";
import { useSlides } from "./hooks/slides";
import { useTapped } from "./hooks/tapped";
import { useWhileItStands } from "./hooks/while_it_stands";
import { Message, VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import { Words } from "./words";
import "./conversation.css";

export function Conversation({
  conversation: { listening, feed: said },
  bubbleTapped,
  circleTapped,
}: {
  readonly conversation: ConversationShown;
  readonly bubbleTapped: (bubble: BubbleShown["id"]) => void;
  readonly circleTapped: ((bubble: BubbleShown["id"]) => void) | null;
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
            bubbleTapped={bubbleTapped}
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
  bubbleTapped,
  circleTapped,
}: {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
  readonly justSaid: boolean;
  readonly bubbleTapped: (bubble: BubbleShown["id"]) => void;
  readonly circleTapped: ((bubble: BubbleShown["id"]) => void) | null;
}) {
  const { id, voice, words, unfinished, original, notCaptioned } = bubble;
  const { whose, look } = drawnFor(voice);
  const drawn = useRef<HTMLDivElement>(null);
  useTapped(drawn, original === null ? null : () => bubbleTapped(id));
  const name = opensRun ? voice?.name : undefined;
  useSlides(drawn, FOLDS, [name, original?.shown, notCaptioned].join());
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
        bubble={drawn}
      >
        {voice === null || !opensRun ? null : <Speaker voice={voice} />}
        <Words says={{ words, unfinished }} original={original === null ? null : original.shown} justSaid={justSaid} />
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
  readonly circleTapped: ((bubble: BubbleShown["id"]) => void) | null;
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
