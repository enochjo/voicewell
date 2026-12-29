import { Children, type ReactNode } from "react";
import type { Told } from "../core/happening";
import "./sentence.css";

export type Holds = "made_name" | "own_words";

export function SentencePlace({
  corner,
  sentence,
  line,
  button,
  children,
}: {
  readonly corner: ReactNode;
  readonly sentence: ReactNode;
  readonly line: string | null;
  readonly button: ReactNode;
  readonly children?: ReactNode;
}) {
  return (
    <main className="place">
      <header className="place-head">
        Voicewell
        {corner}
      </header>
      {sentence === null ? null : <h1 className="sentence">{sentence}</h1>}
      {children}
      <div className="place-end">
        {line === null ? null : (
          <p className="quiet-line" role="status">
            {line}
          </p>
        )}
        {button}
        {button === null ? null : <AboutLink />}
      </div>
    </main>
  );
}

const AboutLink = () => (
  <a className="about-link" href="/about/" target="_blank" rel="noopener">
    Privacy and support
  </a>
);

export function SentenceLine({ children }: { readonly children: ReactNode }) {
  return (
    <span className="sentence-line">
      {Children.map(children, (part) =>
        typeof part === "string" ? <span className="sentence-words">{part}</span> : part,
      )}
    </span>
  );
}

export function Pick({
  children,
  holds,
  open,
  onClick,
}: {
  readonly children: string;
  readonly holds: Holds;
  readonly open: boolean;
  readonly onClick: (() => Told) | null;
}) {
  return (
    <button
      type="button"
      className={holds === "made_name" ? "sentence-pick made-name" : "sentence-pick"}
      aria-expanded={open}
      disabled={onClick === null}
      onClick={onClick ?? undefined}
    >
      {children}
    </button>
  );
}
