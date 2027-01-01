import { type ReactNode, useRef } from "react";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import type { Timed } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { FOLDS, GIVES_WAY, TAKES_OVER } from "../look/motion";
import { AboutIcon, PickIcon } from "./icons";
import "./sentence.css";

export function SentencePlace({
  corner,
  instead,
  sentence,
  line,
  button,
  folds,
  children,
}: {
  readonly corner: ReactNode;
  readonly instead: { readonly open: boolean; readonly drawn: ReactNode } | null;
  readonly sentence: ReactNode;
  readonly line: string | null;
  readonly button: ReactNode;
  readonly folds: Timed;
  readonly children?: ReactNode;
}) {
  const place = useRef<HTMLElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const says = useRef<HTMLParagraphElement>(null);
  const aboveTheEnd = () =>
    says.current === null || end.current === null
      ? 0
      : says.current.offsetTop + says.current.offsetHeight - end.current.offsetHeight;
  const endsAt = () => (end.current === null ? 0 : end.current.offsetTop + end.current.offsetHeight);
  useSent(
    () => [
      { part: place.current, line: "top", cuts: null },
      { part: end.current, line: endsAt(), cuts: null },
      { part: says.current, line: aboveTheEnd(), cuts: null },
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
      {instead?.drawn}
      <GivesWay named="place-rest" gone={instead?.open ?? false}>
        {sentence === null ? null : <h1 className="sentence">{sentence}</h1>}
        {children}
      </GivesWay>
      <div className={line === null && button === null ? "place-end holds-nothing" : "place-end"} ref={end}>
        {line === null ? null : (
          <p className="quiet-line" role="status" ref={says}>
            {line}
          </p>
        )}
        <GivesWay named="place-button" gone={button === null}>
          {button}
        </GivesWay>
      </div>
    </main>
  );
}

function GivesWay({
  named,
  gone,
  children,
}: {
  readonly named: string;
  readonly gone: boolean;
  readonly children: ReactNode;
}) {
  const part = useRef<HTMLDivElement>(null);
  const [drawn] = useKeptUntilGone(gone ? null : children);
  useChanged(part, { look: "opacity", ...(gone ? GIVES_WAY : TAKES_OVER), there: null }, gone);
  return (
    <div className={gone ? `${named} gone` : named} inert={gone} ref={part}>
      {drawn}
    </div>
  );
}

const AboutLink = () => (
  <a className="about-link" href="/about/" target="_blank" rel="noopener" aria-label="Privacy and support">
    <AboutIcon />
  </a>
);

export function SentenceLine({ words, children }: { readonly words: string; readonly children: ReactNode }) {
  return (
    <>
      <span className="sentence-words">{words}</span>
      {children}
    </>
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
