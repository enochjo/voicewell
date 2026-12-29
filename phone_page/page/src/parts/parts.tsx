import { type ReactNode, type RefObject, useCallback, useRef } from "react";
import type { Told } from "../core/happening";
import type { PageHeld } from "../core/held";
import { languagesShown } from "../core/languages";
import type { GoogleButtonShown } from "../core/sign_in";
import { useChanged } from "../look/hooks/changed";
import { TURNS } from "../look/motion";
import { usePage } from "../world/page_given";
import type { Holds } from "./sentence";
import "./parts.css";

interface ButtonGiven {
  readonly children: ReactNode;
  readonly onClick: (() => Told) | null;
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

export function GoogleButton({ shown: { clientId, stage } }: { readonly shown: GoogleButtonShown }) {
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
  readonly field: RefObject<HTMLInputElement | null>;
  readonly label: string;
  readonly name: string | null;
}) {
  return (
    <input
      ref={field}
      className="field"
      aria-label={label}
      placeholder={label}
      defaultValue={name ?? undefined}
      autoCapitalize="words"
      autoComplete="off"
      enterKeyHint="done"
    />
  );
}

export function typedIn(field: RefObject<HTMLInputElement | null>): string {
  if (field.current === null) {
    throw new Error("Nobody can have typed in a field that isn't drawn");
  }
  return field.current.value;
}

export function Choices({ children }: { readonly children: ReactNode }) {
  return <div className="choices">{children}</div>;
}

export function Choice({
  children,
  is,
  holds,
  onClick,
}: {
  readonly children: string;
  readonly is: "chosen" | "another";
  readonly holds: Holds;
  readonly onClick: () => Told;
}) {
  return (
    <button
      type="button"
      className={holds === "made_name" ? `choice made-name ${is}` : `choice ${is}`}
      aria-pressed={is === "chosen"}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

export function LanguageChoices({ page }: { readonly page: PageHeld }) {
  const { happened } = usePage();
  return (
    <Choices>
      {languagesShown(page).map(({ language, name, chosen }) => (
        <Choice
          key={language}
          holds="own_words"
          is={chosen ? "chosen" : "another"}
          onClick={() => happened({ kind: "speaks_chosen", language })}
        >
          {name}
        </Choice>
      ))}
    </Choices>
  );
}

export function Switch({ on }: { readonly on: boolean }) {
  const fill = useRef<HTMLSpanElement>(null);
  const knob = useRef<HTMLSpanElement>(null);
  useChanged(fill, { look: "opacity", ...TURNS, there: null }, on);
  useChanged(knob, { look: "transform", ...TURNS, there: null }, on);
  return (
    <span className={on ? "switch on" : "switch"} aria-hidden="true">
      <span className="switch-fill" ref={fill} />
      <span className="switch-knob" ref={knob} />
    </span>
  );
}
