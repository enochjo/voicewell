// A place that says what will happen in one sentence. A tap changes some of its words. Its look is sentence.css.
import { Children, type ReactNode } from "react";
import "./sentence.css";

/** A place that isn't a conversation: Voicewell's name with `corner` across from it, `sentence`, `children`, and at its
 * end its one `button`, under a short `line` on what is in the way, or null. */
export function SentencePlace({
  corner,
  sentence,
  line,
  button,
  children,
}: {
  readonly corner?: ReactNode;
  readonly sentence?: ReactNode;
  readonly line: string | null;
  readonly button?: ReactNode;
  readonly children?: ReactNode;
}) {
  return (
    <main className="place">
      <header className="place-head">
        Voicewell
        {corner}
      </header>
      {sentence === undefined ? null : <h1 className="sentence">{sentence}</h1>}
      {children}
      <div className="place-end">
        {line === null ? null : (
          <p className="place-line" role="status">
            {line}
          </p>
        )}
        {button}
      </div>
    </main>
  );
}

/** One line of a sentence, of words and Picks. Where it is too long, a name people made is cut short. With `room` for 2 it
 * is always two lines tall, and wraps instead. */
export function SentenceLine({ room, children }: { readonly room: 1 | 2; readonly children: ReactNode }) {
  return (
    <span className={room === 1 ? "sentence-line" : "sentence-line two"}>
      {Children.map(children, (part) =>
        typeof part === "string" ? <span className="sentence-words">{part}</span> : part,
      )}
    </span>
  );
}

/** Words in a sentence that a tap changes, `open` while what they opened is. `madeName` says people made that name. With a
 * null `onClick` they can't be tapped yet, and are grey. */
export function Pick({
  children,
  madeName,
  open,
  onClick,
}: {
  readonly children: string;
  readonly madeName: boolean;
  readonly open: boolean;
  readonly onClick: (() => void) | null;
}) {
  return (
    <button
      type="button"
      className={madeName ? "sentence-pick made-name" : "sentence-pick"}
      aria-expanded={open}
      disabled={onClick === null}
      onClick={onClick ?? undefined}
    >
      {children}
    </button>
  );
}
