import { type RefObject, useRef, useState } from "react";
import { ReceiptPaper } from "../account/receipt";
import { type EndedShown, endedShown } from "../core/ending";
import type { PlaceOf } from "../core/place";
import { useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { usePulsing } from "../look/hooks/pulsing";
import { useResized } from "../look/hooks/resized";
import { useSent } from "../look/hooks/sent";
import { GIVES_WAY, TAKES_OVER, timed } from "../look/motion";
import { motionTime } from "../look/token_values";
import { MainButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { BecomeAMember } from "./become_a_member";
import { usePreparingRead } from "./hooks/preparing_read";
import { Message, VOICEWELLS_CIRCLE, VOICEWELLS_NAME, VoicewellsBubble } from "./message";
import { standingIn } from "./session_parts";
import "./ending.css";

const UNROLLS = timed("--motion-unroll", "unrolling");
const oncePreparingIsRead = (then: () => void) => clock.after(motionTime("--motion-prepared"), then);

interface EndingGiven {
  readonly place: PlaceOf<"session_ended">;
  readonly session: RefObject<HTMLElement | null>;
  readonly comes: boolean;
  readonly toTheEnd: () => void;
}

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
  const read = usePreparingRead(!comes, oncePreparingIsRead);
  const tall = () => bubble.current?.getBoundingClientRect().height ?? 0;
  useResized(tall, toTheEnd);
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
  useChanged(line, { look: "opacity", ...GIVES_WAY }, over);
  return (
    <p className={over ? "over" : undefined} inert={over} ref={line}>
      {told.stage === "come" ? null : <WaitingDot going={!over} />}
      <span>{told.says}</span>
    </p>
  );
}

const WAITS = timed("--motion-wait", "gently");

function WaitingDot({ going }: { readonly going: boolean }) {
  const dot = useRef<HTMLSpanElement>(null);
  usePulsing(dot, "var(--wait-dim)", WAITS, going);
  return <span className="waiting-dot" ref={dot} aria-hidden="true" />;
}
