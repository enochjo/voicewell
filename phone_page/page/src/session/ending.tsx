import { type RefObject, useRef } from "react";
import { ReceiptPaper, timeShown } from "../account/receipt";
import { endedShown, lineOverShown, type ReceiptLineShown } from "../core/ending";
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
  const shown = endedShown(page, { preparingRead: true, time: timeShown(world) });
  if (shown.kind === "hosts") {
    return <HostsEnding {...given} />;
  }
  return (
    <VoicewellsBubble comes={comes ? "rising" : "standing"}>
      <div className="voicewell-says ended-guest" role="status">
        <p>{shown.line}</p>
        <MainButton onClick={() => happened({ kind: "start_another_tapped" })}>Go to Start</MainButton>
      </div>
    </VoicewellsBubble>
  );
}

function HostsEnding({ session, comes, toTheEnd }: EndingGiven) {
  const { happened, page, world, drawAgain } = usePage();
  const bubble = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const circle = useRef<HTMLDivElement>(null);
  const preparingRead = usePreparingRead(!comes, oncePreparingIsRead, drawAgain);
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
  const shown = endedShown(page, { preparingRead, time: timeShown(world) });
  if (shown.kind !== "hosts") {
    return null;
  }
  const { line, said, come } = shown;
  return (
    <Message
      circle={<div ref={circle}>{VOICEWELLS_CIRCLE}</div>}
      comes={comes ? "rising" : "standing"}
      run="opens"
      whose="voicewell"
      bubble={bubble}
    >
      <div className="ended-slot">
        <div className="ended-sheet" ref={sheet}>
          {VOICEWELLS_NAME}
          <div role="status">
            {line}
            <Told lines={said} />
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

function Told({ lines }: { readonly lines: readonly ReceiptLineShown[] }) {
  return (
    <div className="ended-told">
      {lines.map((line, at) => (
        <Line key={line.kind === "waits" ? line.stage : line.kind} told={line} first={at === 0} />
      ))}
    </div>
  );
}

function Line({ told, first }: { readonly told: ReceiptLineShown; readonly first: boolean }) {
  const line = useRef<HTMLParagraphElement>(null);
  const over = lineOverShown(told);
  useCameIn(line, first ? null : { from: { opacity: 0 }, ...TAKES_OVER });
  useChanged(line, { look: "opacity", ...GIVES_WAY, there: null }, over);
  return (
    <p className={over ? "over" : undefined} inert={over} ref={line}>
      {told.kind === "waits" ? <WaitingDot going={!over} /> : null}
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
