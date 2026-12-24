// Voicewell's last word once a session has ended. Its Host is told the Receipt is being prepared, then the Receipt unrolls
// over a button that stands still. A Guest is offered to become a Member. Its look is ending.css.
import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ReceiptPaper } from "../account/receipt";
import { type EndedShown, endedShown } from "../core/ending";
import type { PlaceOf } from "../core/place";
import { GIVES_WAY, TAKES_OVER, type Timed, useCameIn, useChanged, usePulsing, useSent } from "../look/motion";
import { motionTime } from "../look/token_values";
import { MainButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { BecomeAMember } from "./become_a_member";
import { Message, VOICEWELLS_CIRCLE, VOICEWELLS_NAME, VoicewellsBubble } from "./message";
import { standingIn } from "./session_parts";
import "./ending.css";

const UNROLLS: Timed = { lasts: "--motion-unroll", eases: "unrolling" };

/** What an Ending takes. */
interface EndingGiven {
  readonly place: PlaceOf<"session_ended">;
  /** The session it stands at the end of. */
  readonly session: RefObject<HTMLElement | null>;
  /** Whether it has just come, rather than being there when the page was first drawn. */
  readonly comes: boolean;
  /** Takes a reader at the session's end on to its new end. */
  readonly toTheEnd: () => void;
}

/** That the session on `place` has ended, and what its Host or a Guest may do next. */
export function Ending(given: EndingGiven) {
  const { place, comes } = given;
  const { happened } = usePage();
  if (place.hosted !== null) {
    return <HostsEnding {...given} />;
  }
  const { line } = endedShown(place, true);
  return (
    <VoicewellsBubble rises={comes}>
      <div className="voicewell-says ended-guest" role="status">
        <p>{line}</p>
        <BecomeAMember
          place={place}
          then={<MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Go to Start</MainButton>}
        />
      </div>
    </VoicewellsBubble>
  );
}

function HostsEnding({ place, session, comes, toTheEnd }: EndingGiven) {
  const { happened } = usePage();
  const bubble = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const circle = useRef<HTMLDivElement>(null);
  const [read, setRead] = useState(!comes);
  useEffect(() => clock.after(motionTime("--motion-prepared"), () => setRead(true)), []);
  const tall = () => bubble.current?.getBoundingClientRect().height ?? 0;
  const before = tall();
  useLayoutEffect(() => {
    if (tall() !== before) {
      toTheEnd();
    }
  });
  // As the Bubble grows taller, its sheet comes out over its foot. For a reader at the end, the foot stays still and all
  // above goes up; for others, the foot goes down.
  useSent(
    () => [
      ...standingIn(session.current),
      [circle.current, "top"],
      [bubble.current, "bottom"],
      [sheet.current, -tall()],
    ],
    UNROLLS,
  );
  const { line, receipt } = endedShown(place, read);
  return (
    <Message circle={<div ref={circle}>{VOICEWELLS_CIRCLE}</div>} rises={comes} wide bubble={bubble}>
      <div className="ended-slot">
        <div className="ended-sheet" ref={sheet}>
          {VOICEWELLS_NAME}
          <div role="status">
            {line}
            {receipt === null ? null : <Told receipt={receipt} />}
          </div>
          {receipt === null || receipt.came === null ? null : <ReceiptPaper receipt={receipt.came} />}
        </div>
      </div>
      <div className="ended-foot">
        <MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Start another session</MainButton>
      </div>
    </Message>
  );
}

type ToldOf = NonNullable<EndedShown["receipt"]>;

// What the Host is told of the Receipt. Each line gives way to the next in the same place, which keeps the tallest's room.
function Told({ receipt }: { readonly receipt: ToldOf }) {
  const [told, setTold] = useState([receipt]);
  if (!told.some(({ stage }) => stage === receipt.stage)) {
    setTold([...told, receipt]);
  }
  return (
    <div className="ended-told">
      {told.map((each, at) => (
        <Line key={each.stage} told={each} first={at === 0} over={each.stage !== receipt.stage} />
      ))}
    </div>
  );
}

function Line({ told, first, over }: { readonly told: ToldOf; readonly first: boolean; readonly over: boolean }) {
  const line = useRef<HTMLParagraphElement>(null);
  useCameIn(line, first ? null : { from: { opacity: 0 }, ...TAKES_OVER });
  useChanged(line, "opacity", GIVES_WAY, [over]);
  return (
    <p className={over ? "over" : undefined} inert={over} ref={line}>
      {told.stage === "come" ? null : <WaitingDot going={!over} />}
      <span>{told.says}</span>
    </p>
  );
}

const WAITS: Timed = { lasts: "--motion-wait", eases: "gently" };

// The dot beside a line that waits, dimming and coming back while it is `going`.
function WaitingDot({ going }: { readonly going: boolean }) {
  const dot = useRef<HTMLSpanElement>(null);
  usePulsing(dot, "var(--wait-dim)", WAITS, going);
  return <span className="waiting-dot" ref={dot} aria-hidden="true" />;
}
