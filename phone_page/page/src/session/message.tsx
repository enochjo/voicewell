// One Bubble and the circle of whoever said it on its right, Voicewell included.
import { type ReactNode, type Ref, useRef } from "react";
import { type Arrival, type Timed, useCameIn, usePulsing } from "../look/motion";
import "./message.css";

const RISES: Arrival = {
  from: { opacity: 0, transform: "translateY(var(--rise-from))" },
  lasts: "--motion-rise",
  eases: "gently",
};

/** One message: a Bubble, and what stands in its `circle`'s place. It `rises` in if it has just come, `continues` a Voice's
 * run close under the one before, and takes the whole column if `wide`. `bubble` is given the Bubble's element. */
export function Message({
  circle,
  rises,
  continues = false,
  wide = false,
  bubble,
  children,
}: {
  readonly circle: ReactNode;
  readonly rises: boolean;
  readonly continues?: boolean;
  readonly wide?: boolean;
  readonly bubble?: Ref<HTMLDivElement>;
  readonly children: ReactNode;
}) {
  const message = useRef<HTMLDivElement>(null);
  useCameIn(message, rises ? RISES : null);
  return (
    <div className={`message${continues ? " continues" : ""}${wide ? " wide" : ""}`} ref={message}>
      <div className="bubble" ref={bubble}>
        {children}
      </div>
      <div className="circle-place">{circle}</div>
    </div>
  );
}

export const VOICEWELLS_CIRCLE = <span className="circle voicewell">V</span>;
export const VOICEWELLS_NAME = <div className="speaker voicewell">Voicewell</div>;

/** What Voicewell itself says in the conversation, under its own name and circle. It `rises` in if it has just come. */
export function VoicewellsBubble({ rises, children }: { readonly rises: boolean; readonly children: ReactNode }) {
  return (
    <Message circle={VOICEWELLS_CIRCLE} rises={rises} wide>
      {VOICEWELLS_NAME}
      {children}
    </Message>
  );
}

const WAITS: Timed = { lasts: "--motion-wait", eases: "gently" };

/** A small blue dot, dimming and coming back while it is `going`. */
export function WaitingDot({ going = true }: { readonly going?: boolean }) {
  const dot = useRef<HTMLSpanElement>(null);
  usePulsing(dot, "var(--wait-dim)", WAITS, going);
  return <span className="waiting-dot" ref={dot} aria-hidden="true" />;
}
