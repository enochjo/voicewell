import { type ReactNode, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { FOLDS } from "../look/motion";
import { AboutIcon, PickIcon } from "./icons";
import "./sentence.css";

export function SentencePlace({
  corner,
  sentence,
  line,
  button,
  folds,
  children,
}: {
  readonly corner: ReactNode;
  readonly sentence: ReactNode;
  readonly line: string | null;
  readonly button: ReactNode;
  readonly folds: Timed;
  readonly children?: ReactNode;
}) {
  const place = useRef<HTMLElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const endsAt = () => (end.current === null ? 0 : end.current.offsetTop + end.current.offsetHeight);
  useSent(
    () => [
      { part: place.current, line: "top", cuts: null },
      { part: end.current, line: endsAt(), cuts: null },
    ],
    folds,
    null,
  );
  return (
    <main className="place" ref={place}>
      <header className="place-head">
        Voicewell
        <div className="place-corner">
          <AboutLink />
          {corner}
        </div>
      </header>
      {sentence === null ? null : <h1 className="sentence">{sentence}</h1>}
      {children}
      <div className="place-end" ref={end}>
        {line === null ? null : (
          <p className="quiet-line" role="status">
            {line}
          </p>
        )}
        {button}
      </div>
    </main>
  );
}

const AboutLink = () => (
  <a className="about-link" href="/about/" target="_blank" rel="noopener" aria-label="Privacy and support">
    <AboutIcon />
  </a>
);

export function SentenceLine({ words, children }: { readonly words: string; readonly children: ReactNode }) {
  return (
    <span className="sentence-line">
      <span className="sentence-words">{words}</span>
      {children}
    </span>
  );
}

export const Named = ({ children }: { readonly children: string }) => (
  <span className="sentence-named">{children}</span>
);

export function Pick({
  children,
  open,
  onClick,
}: {
  readonly children: string;
  readonly open: boolean;
  readonly onClick: () => void;
}) {
  const arrow = useRef<HTMLSpanElement>(null);
  useChanged(arrow, { look: "transform", ...FOLDS, there: null }, open);
  return (
    <button type="button" className="sentence-named sentence-pick" aria-expanded={open} onClick={onClick}>
      <span className="sentence-picked">{children}</span>
      <span className="sentence-arrow" ref={arrow}>
        <PickIcon />
      </span>
    </button>
  );
}
