import { type RefObject, useRef } from "react";
import { ReceiptPaper, timeShown } from "../account/receipt";
import { endedShown, type ReceiptLineShown } from "../core/ending";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { RISING, STANDING, type Whether } from "../look/hooks/looks";
import { useResized } from "../look/hooks/resized";
import { useSent } from "../look/hooks/sent";
import { GIVES_WAY, TAKES_OVER, timed } from "../look/motion";
import { MainButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { useWhileItStands } from "./hooks/while_it_stands";
import { Message, VOICEWELLS_CIRCLE, VOICEWELLS_NAME, VoicewellsBubble } from "./message";
import { pulsing } from "./pulsing";
import { standingIn } from "./session_parts";
import "./ending.css";

const UNROLLS = timed("--motion-unroll", "--ease-unrolling");

interface EndingGiven {
  readonly session: RefObject<HTMLElement | null>;
  readonly comes: Whether;
  readonly toTheEnd: () => void;
}

export function Ending(given: EndingGiven) {
  const { comes } = given;
  const { happened, page, world } = usePage();
  const { line, said } = endedShown(page, timeShown(world));
  if (said !== null) {
    return <HostsEnding {...given} />;
  }
  return (
    <VoicewellsBubble comes={comes}>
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
  const { line, said, come } = endedShown(page, timeShown(world));
  return (
    <Message
      circle={<div ref={circle}>{VOICEWELLS_CIRCLE}</div>}
      comes={comes}
      run="opens"
      whose="voicewell"
      bubble={bubble}
    >
      <div className="ended-slot">
        <div className="ended-sheet" ref={sheet}>
          {VOICEWELLS_NAME}
          <div role="status">
            {line}
            {said === null ? null : <Said lines={said} />}
          </div>
          {come === null ? null : <ReceiptPaper receipt={come} />}
        </div>
      </div>
      <div className="ended-foot">
        <MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Start another session</MainButton>
      </div>
    </Message>
  );
}

const COMES_AFTER: Arrival = { from: { opacity: 0 }, ...TAKES_OVER };

function Said({ lines }: { readonly lines: readonly ReceiptLineShown[] }) {
  return (
    <div className="ended-told">
      {lines.map((line, at) => (
        <Line key={line.stage} told={line} first={at === 0} />
      ))}
    </div>
  );
}

function Line({
  told: { says, waits: isWaiting, over },
  first,
}: {
  readonly told: ReceiptLineShown;
  readonly first: boolean;
}) {
  const line = useRef<HTMLParagraphElement>(null);
  useCameIn(line, COMES_AFTER, first ? STANDING : RISING);
  useChanged(line, { look: "opacity", ...GIVES_WAY, there: null }, over);
  return (
    <p className={over ? "over" : undefined} inert={over} ref={line}>
      {isWaiting ? <WaitingDot going={!over} /> : null}
      <span>{says}</span>
    </p>
  );
}

const waits = pulsing("var(--wait-dim)", timed("--motion-wait", "--ease-gently"));

function WaitingDot({ going }: { readonly going: boolean }) {
  const dot = useRef<HTMLSpanElement>(null);
  useWhileItStands(waits, dot, going);
  return <span className="waiting-dot" ref={dot} aria-hidden="true" />;
}
