import { type RefObject, useRef, useState } from "react";
import { ReceiptPaper, timeShown } from "../account/receipt";
import { endedShown, type ReceiptToldShown } from "../core/ending";
import { useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { useResized } from "../look/hooks/resized";
import { useSent } from "../look/hooks/sent";
import { GIVES_WAY, TAKES_OVER, timed } from "../look/motion";
import { motionTime } from "../look/token_values";
import { MainButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { usePreparingRead } from "./hooks/preparing_read";
import { useWhileItStands } from "./hooks/while_it_stands";
import { Message, VOICEWELLS_CIRCLE, VOICEWELLS_NAME, VoicewellsBubble } from "./message";
import { pulsing } from "./pulsing";
import { standingIn } from "./session_parts";
import "./ending.css";

const UNROLLS = timed("--motion-unroll", "--ease-unrolling");
const oncePreparingIsRead = (then: () => void) => clock.after(motionTime("--motion-prepared"), then);

interface EndingGiven {
  readonly session: RefObject<HTMLElement | null>;
  readonly comes: boolean;
  readonly toTheEnd: () => void;
}

export function Ending(given: EndingGiven) {
  const { comes } = given;
  const { happened, page, world } = usePage();
  const { line, receipt } = endedShown(page, true, timeShown(world));
  if (receipt !== null) {
    return <HostsEnding {...given} />;
  }
  return (
    <VoicewellsBubble rises={comes}>
      <div className="voicewell-says ended-guest" role="status">
        <p>{line}</p>
        <MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Go to Start</MainButton>
      </div>
    </VoicewellsBubble>
  );
}

function HostsEnding({ session, comes, toTheEnd }: EndingGiven) {
  const { happened, page, world } = usePage();
  const bubble = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const circle = useRef<HTMLDivElement>(null);
  const read = usePreparingRead(!comes, oncePreparingIsRead);
  const tall = () => bubble.current?.getBoundingClientRect().height ?? 0;
  useResized(tall, toTheEnd);
  useSent(
    () => [
      ...standingIn(session.current),
      { part: circle.current, line: "top", cuts: null },
      { part: bubble.current, line: "bottom", cuts: null },
      { part: sheet.current, line: -tall(), cuts: null },
    ],
    UNROLLS,
    null,
  );
  const { line, receipt } = endedShown(page, read, timeShown(world));
  return (
    <Message
      circle={<div ref={circle}>{VOICEWELLS_CIRCLE}</div>}
      rises={comes}
      continues={false}
      whose="voicewell"
      bubble={bubble}
    >
      <div className="ended-slot">
        <div className="ended-sheet" ref={sheet}>
          {VOICEWELLS_NAME}
          <div role="status">
            {line}
            {receipt === null ? null : <Told receipt={receipt} />}
          </div>
          {receipt?.stage === "come" ? <ReceiptPaper receipt={receipt.came} /> : null}
        </div>
      </div>
      <div className="ended-foot">
        <MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Start another session</MainButton>
      </div>
    </Message>
  );
}

function Told({ receipt }: { readonly receipt: ReceiptToldShown }) {
  const [told, setTold] = useState([receipt]);
  if (told.every(({ stage }) => stage !== receipt.stage)) {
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

function Line({
  told,
  first,
  over,
}: {
  readonly told: ReceiptToldShown;
  readonly first: boolean;
  readonly over: boolean;
}) {
  const line = useRef<HTMLParagraphElement>(null);
  useCameIn(line, first ? null : { from: { opacity: 0 }, ...TAKES_OVER });
  useChanged(line, { look: "opacity", ...GIVES_WAY, there: null }, over);
  return (
    <p className={over ? "over" : undefined} inert={over} ref={line}>
      {told.stage === "come" ? null : <WaitingDot going={!over} />}
      <span>{told.says}</span>
    </p>
  );
}

const waits = pulsing("var(--wait-dim)", timed("--motion-wait", "--ease-gently"));

function WaitingDot({ going }: { readonly going: boolean }) {
  const dot = useRef<HTMLSpanElement>(null);
  useWhileItStands(waits, dot, going);
  return <span className="waiting-dot" ref={dot} aria-hidden="true" />;
}
