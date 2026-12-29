import { type ReactNode, type RefObject, useCallback, useRef } from "react";
import type { Told } from "../core/happening";
import type { PageHeld } from "../core/held";
import { languagesShown } from "../core/languages";
import type { GoogleButtonShown } from "../core/sign_in";
import { useChanged } from "../look/hooks/changed";
import { TURNS } from "../look/motion";
import { worn } from "../look/worn";
import { usePage } from "../world/page_given";
import type { Holds } from "./sentence";
import "./parts.css";

interface ButtonGiven {
  readonly children: ReactNode;
  readonly onClick: (() => Told) | null;
}

type ButtonLook = "main-button" | "quiet-button" | "quiet-button short" | "quiet-button of-two-lines" | "danger-button";

function Filled({ look, children, onClick }: ButtonGiven & { readonly look: ButtonLook }) {
  return (
    <button type="button" className={`${look} button`} disabled={onClick === null} onClick={onClick ?? undefined}>
      {children}
    </button>
  );
}

export const MainButton = (given: ButtonGiven) => <Filled look="main-button" {...given} />;
export const QuietButton = (given: ButtonGiven) => <Filled look="quiet-button" {...given} />;
export const ShortButton = (given: ButtonGiven) => <Filled look="quiet-button short" {...given} />;
export const TwoLineButton = (given: ButtonGiven) => <Filled look="quiet-button of-two-lines" {...given} />;
export const DangerButton = (given: ButtonGiven) => <Filled look="danger-button" {...given} />;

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
  stands,
}: {
  readonly field: RefObject<HTMLInputElement | null>;
  readonly label: string;
  readonly name: string | null;
  readonly stands: "alone" | "beside_a_button";
}) {
  return (
    <input
      ref={field}
      className={stands === "alone" ? "field" : "field beside-a-button"}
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
  readonly children: ReactNode;
  readonly is: "chosen" | "another";
  readonly holds: Holds;
  readonly onClick: () => Told;
}) {
  return (
    <button
      type="button"
      className={worn("choice", holds === "made_name" ? "made-name" : null, is === "chosen" ? "chosen" : null)}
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
