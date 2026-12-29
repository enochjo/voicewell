import { type ReactNode, type RefObject, useRef } from "react";
import {
  type BubbleShown,
  CORRECTED_SHOWN_FOR_SECONDS,
  type ConversationShown,
  voicesNameableShown,
} from "../core/conversation";
import type { Told } from "../core/happening";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useTimedSince } from "../look/hooks/last_drawn";
import { RISING, type Whether } from "../look/hooks/looks";
import { type Stands, useSent } from "../look/hooks/sent";
import { asLongAs, FADES_IN, FOLDS, GIVES_WAY, timedAfter } from "../look/motion";
import { worn } from "../look/worn";
import { PersonIcon } from "../parts/icons";
import { Under } from "../parts/under";
import { usePage } from "../world/page_given";
import { useComingLater } from "./hooks/coming";
import { useSessionMotions } from "./hooks/session_motions";
import { useSlides } from "./hooks/slides";
import { useTapped } from "./hooks/tapped";
import { useWhileDrawn } from "./hooks/while_it_stands";
import { Message, VoicewellsBubble } from "./message";
import { circleOf, markedAs } from "./session_parts";
import { Words } from "./words";
import "./conversation.css";

export function Conversation({
  conversation: { listening, feed: said, originalsShown },
}: {
  readonly conversation: ConversationShown;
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
          <Said key={item.bubble.id} bubble={item.bubble} opensRun={item.opensRun} comes={comes} />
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
}: {
  readonly bubble: BubbleShown;
  readonly opensRun: boolean;
  readonly comes: Whether;
}) {
  const { happened } = usePage();
  const { id, voice, words, ends, original } = bubble;
  const isUnfinished = ends.kind === "on_its_way";
  const notCaptioned = isUnfinished ? null : ends.notCaptioned;
  const { whose, look } = drawnFor(voice);
  const drawn = useRef<HTMLDivElement>(null);
  useTapped(drawn, original === null ? null : { tapped: () => happened({ kind: "bubble_tapped", bubble: id }) });
  useSlides(drawn, FOLDS, original?.shown ?? false);
  return (
    <li className={worn(opensRun ? null : "continues", look)}>
      <Message
        circle={<div {...markedAs(circleOf(id))}>{opensRun ? <VoicesCircle bubble={bubble} /> : null}</div>}
        comes={comes}
        run={opensRun ? "opens" : "continues"}
        whose={whose}
        bubble={drawn}
      >
        {voice === null || !opensRun ? null : <Speaker voice={voice} />}
        <Words
          says={{ words, unfinished: isUnfinished }}
          original={original === null ? null : original.shown}
          comes={comes}
        />
        <Original original={original} />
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

function Original({ original }: Pick<BubbleShown, "original">) {
  return original === null ? null : (
    <Under open={original.shown} folds={FOLDS} foldedAway={null}>
      <AsHeard shown={original.shown}>{original.words}</AsHeard>
    </Under>
  );
}

function AsHeard({ shown, children }: { readonly shown: boolean; readonly children: string }) {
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
  readonly look: string | null;
} {
  if (voice === null) {
    return { whose: "unidentified", look: null };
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

function VoicesCircle({ bubble: { id, voice } }: { readonly bubble: BubbleShown }) {
  const { happened, page } = usePage();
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
      names={
        voicesNameableShown(page)
          ? { name: voice.name, tapped: () => happened({ kind: "circle_tapped", bubble: id }) }
          : null
      }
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

const GLOWS: Arrival = { from: { opacity: 1 }, ...asLongAs(CORRECTED_SHOWN_FOR_SECONDS, "--ease-slowing") };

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
