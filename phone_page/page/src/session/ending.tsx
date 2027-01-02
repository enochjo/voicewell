import { useRef } from "react";
import { ReceiptPaper, timeShown } from "../account/receipt";
import { endedShown, type ToldShown } from "../core/ending";
import { useCameIn } from "../look/hooks/came_in";
import { useChanged } from "../look/hooks/changed";
import { GIVES_WAY, TAKES_OVER, timed } from "../look/motion";
import { motionTime } from "../look/token_values";
import { MainButton } from "../parts/parts";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useEveryStage } from "./hooks/every_stage";
import { usePreparingRead } from "./hooks/preparing_read";
import { useWhileItStands } from "./hooks/while_it_stands";
import { Message, VOICEWELLS_CIRCLE, VOICEWELLS_NAME, VoicewellsBubble } from "./message";
import { pulsing } from "./pulsing";
import { markedAs } from "./session_parts";
import "./ending.css";

const oncePreparingIsRead = (then: () => void) => clock.after(motionTime("--motion-prepared"), then);

export function Ending({ comes }: { readonly comes: boolean }) {
  const { happened, page, world } = usePage();
  const shown = endedShown(page, true, timeShown(world));
  if (shown === null) {
    return null;
  }
  const { line, receipt } = shown;
  if (receipt !== null) {
    return <HostsEnding comes={comes} />;
  }
  return (
    <div {...markedAs("ending")}>
      <VoicewellsBubble rises={comes}>
        <div className="voicewell-says" role="status">
          <p>{line}</p>
          <MainButton onClick={() => happened({ kind: "done_tapped" })}>Done</MainButton>
        </div>
      </VoicewellsBubble>
    </div>
  );
}

function HostsEnding({ comes }: { readonly comes: boolean }) {
  const { happened, page, world } = usePage();
  const read = usePreparingRead(!comes, oncePreparingIsRead);
  const shown = endedShown(page, read, timeShown(world));
  if (shown === null) {
    return null;
  }
  const { line, receipt } = shown;
  return (
    <div {...markedAs("ending")}>
      <Message circle={VOICEWELLS_CIRCLE} rises={comes} continues={false} whose="voicewell" bubble={null}>
        <div className="ended-sheet">
          {VOICEWELLS_NAME}
          <div role="status">
            {line}
            {receipt?.says ? <Told now={{ stage: receipt.stage, says: receipt.says }} /> : null}
          </div>
          {receipt?.stage === "come" ? <ReceiptPaper receipt={receipt.came} /> : null}
        </div>
        <div className="ended-foot" {...markedAs("foot")}>
          <MainButton onClick={() => happened({ kind: "done_tapped" })}>Done</MainButton>
        </div>
      </Message>
    </div>
  );
}

function Told({ now }: { readonly now: ToldShown }) {
  const told = useEveryStage(now);
  return (
    <div className="ended-told">
      {told.map((each, at) => (
        <Line key={each.stage} told={each} first={at === 0} over={each.stage !== now.stage} />
      ))}
    </div>
  );
}

function Line({ told, first, over }: { readonly told: ToldShown; readonly first: boolean; readonly over: boolean }) {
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
