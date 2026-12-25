import { type ReactNode, type Ref, useCallback, useRef } from "react";
import { nameOf } from "../core/languages";
import type { GoogleButtonStage } from "../core/sign_in";
import { useChanged } from "../look/hooks/changed";
import { TURNS } from "../look/motion";
import { usePage } from "../world/page_given";
import { targetLanguages } from "../world/session_messages";
import "./parts.css";

interface ButtonGiven {
  readonly children: ReactNode;
  readonly onClick: (() => void) | null;
}

function Filled({ look, children, onClick }: ButtonGiven & { readonly look: string }) {
  return (
    <button
      type="button"
      className={`${look}-button button`}
      disabled={onClick === null}
      onClick={onClick ?? undefined}
    >
      {children}
    </button>
  );
}

export const MainButton = (given: ButtonGiven) => <Filled look="main" {...given} />;
export const QuietButton = (given: ButtonGiven) => <Filled look="quiet" {...given} />;
export const DangerButton = (given: ButtonGiven) => <Filled look="danger" {...given} />;

export function GoogleButton({ clientId, stage }: { readonly clientId: string; readonly stage: GoogleButtonStage }) {
  const { happened, world } = usePage();
  const drawn = useCallback(
    (parent: HTMLDivElement | null) => (parent === null ? undefined : world.showGoogleButton(parent, clientId)),
    [world, clientId],
  );
  return stage === "offered" ? (
    <div ref={drawn} className="google-button" />
  ) : (
    <>
      <p className="quiet-line" role="status">
        Google's sign-in button couldn't load.
      </p>
      <QuietButton onClick={() => happened({ kind: "google_again_tapped" })}>Try again</QuietButton>
    </>
  );
}

export function NameField({
  field,
  label,
  name,
}: {
  readonly field: Ref<HTMLInputElement>;
  readonly label: string;
  readonly name: string;
}) {
  return (
    <input
      ref={field}
      className="field"
      aria-label={label}
      placeholder={label}
      defaultValue={name}
      autoCapitalize="words"
      autoComplete="off"
      enterKeyHint="done"
    />
  );
}

export function Choices({ children }: { readonly children: ReactNode }) {
  return <div className="choices">{children}</div>;
}

export function Choice({
  children,
  is,
  madeName,
  onClick,
}: {
  readonly children: string;
  readonly is: "chosen" | "another";
  readonly madeName: boolean;
  readonly onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={madeName ? `choice made-name ${is}` : `choice ${is}`}
      aria-pressed={is === "chosen"}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

export function LanguageChoices({ speaks }: { readonly speaks: string | null }) {
  const { happened } = usePage();
  return (
    <Choices>
      {Object.keys(targetLanguages).map((code) => (
        <Choice
          key={code}
          madeName={false}
          is={code === speaks ? "chosen" : "another"}
          onClick={() => happened({ kind: "speaks_chosen", language: code })}
        >
          {nameOf(code)}
        </Choice>
      ))}
    </Choices>
  );
}

export function Switch({ on }: { readonly on: boolean }) {
  const fill = useRef<HTMLSpanElement>(null);
  const knob = useRef<HTMLSpanElement>(null);
  useChanged(fill, { look: "opacity", ...TURNS }, on);
  useChanged(knob, { look: "transform", ...TURNS }, on);
  return (
    <span className={on ? "switch on" : "switch"} role="img" aria-label={on ? "On" : "Off"}>
      <span className="switch-fill" ref={fill} />
      <span className="switch-knob" ref={knob} />
    </span>
  );
}
