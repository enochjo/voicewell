import { type ReactNode, type Ref, useRef } from "react";
import { type Arrival, useCameIn } from "../look/hooks/came_in";
import { timed } from "../look/motion";
import "./message.css";

const RISES: Arrival = {
  from: { opacity: 0, transform: "translateY(var(--rise-from))" },
  ...timed("--motion-rise", "gently"),
};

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

export function VoicewellsBubble({ rises, children }: { readonly rises: boolean; readonly children: ReactNode }) {
  return (
    <Message circle={VOICEWELLS_CIRCLE} rises={rises} wide>
      {VOICEWELLS_NAME}
      {children}
    </Message>
  );
}
