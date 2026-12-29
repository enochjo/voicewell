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

export const READING_IN = "reading in ";

export const SentenceWords = ({ children }: { readonly children: string }) => (
  <span className="sentence-words">{children}</span>
);

export function SentenceLine({ children }: { readonly children: ReactNode }) {
  return (
    <span className="sentence-line">
      {Children.map(children, (part) => (typeof part === "string" ? <SentenceWords>{part}</SentenceWords> : part))}
    </span>
  );
}

export function Pick({
  children,
  holds,
  picking,
}: {
  readonly children: ReactNode;
  readonly holds: Holds;
  readonly picking: { readonly open: boolean; readonly tapped: () => Told } | null;
}) {
  return (
    <button
      type="button"
      className={holds === "made_name" ? "sentence-pick made-name" : "sentence-pick"}
      aria-expanded={picking?.open ?? false}
      disabled={picking === null}
      onClick={picking?.tapped}
    >
      {children}
    </button>
  );
}
