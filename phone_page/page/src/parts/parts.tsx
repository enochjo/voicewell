// The parts more than one place of the Phone page is drawn with: its buttons, a field for a name, choices and a switch.
// Their look is parts.css.
import { type ReactNode, type Ref, useEffect, useRef } from "react";
import { nameOf } from "../core/languages";
import { TURNS, useChanged } from "../look/motion";
import { usePage } from "../world/page_given";
import { targetLanguages } from "../world/session_messages";
import "./parts.css";

const filled = (look: string) =>
  function Filled({ children, onClick }: { readonly children: ReactNode; readonly onClick: (() => void) | null }) {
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
  };

/** Main button: the one thing to do here, filled blue. With a null `onClick`, this and each button below can't be tapped
 * yet, and is grey. */
export const MainButton = filled("main");
/** @public Quiet button: a second thing to do, paler. */
export const QuietButton = filled("quiet");
/** Danger button: what ends, deletes or can't be undone, filled red. */
export const DangerButton = filled("danger");

/** Google's sign-in button for the client `clientId`. */
export function GoogleButton({ clientId }: { readonly clientId: string }) {
  const { world } = usePage();
  const parent = useRef<HTMLDivElement>(null);
  useEffect(() => world.showGoogleButton(parent.current as HTMLDivElement, clientId), [world, clientId]);
  return <div ref={parent} className="google-button" />;
}

/** The `field` a name is typed in, starting on `name`. `label` says whose. */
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

/** Choices in two columns, each a Choice. */
export function Choices({ children }: { readonly children: ReactNode }) {
  return <div className="choices">{children}</div>;
}

/** One choice. `madeName` says people made its name. */
export function Choice({
  children,
  is,
  madeName,
  onClick,
}: {
  readonly children: string;
  readonly is: "chosen" | "another" | "adds";
  readonly madeName: boolean;
  readonly onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={madeName ? `choice made-name ${is}` : `choice ${is}`}
      aria-pressed={is === "adds" ? undefined : is === "chosen"}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

/** Every Target language to choose My language from, by its name in its own script, the one with the code `speaks` marked. */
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

/** A switch, `on` or off. It only shows which: the row it ends takes the tap. */
export function Switch({ on }: { readonly on: boolean }) {
  const fill = useRef<HTMLSpanElement>(null);
  const knob = useRef<HTMLSpanElement>(null);
  useChanged(fill, "opacity", TURNS, [on]);
  useChanged(knob, "transform", TURNS, [on]);
  return (
    <span className={on ? "switch on" : "switch"} role="img" aria-label={on ? "On" : "Off"}>
      <span className="switch-fill" ref={fill} />
      <span className="switch-knob" ref={knob} />
    </span>
  );
}
