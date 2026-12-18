// What the Phone page shows of a session, its Bubbles and the notes among them, drawn from the screen the pure piece gives. The Phone page draws
// it below its recorder's part, and the Benchmark's Viewer draws it as the Phone page did.
import type { KeyboardEvent } from "react";
import {
  bubbleLook,
  feedShown,
  notTranslatedMark,
  type Screen,
  speakingCue,
  voiceShown,
  wordsBeneath,
} from "./pure_piece";
import "./screens.css";

/** The feed of `screen`; each Bubble tapped is handed to `tapped` by its id, or to none, on a page that only shows. */
export function SessionView({
  screen,
  tapped,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly tapped: ((bubble: number) => void) | null;
}) {
  return (
    <ol className="feed">
      {feedShown(screen).map((item, place) => {
        if (item.kind === "note") {
          // A change of the session's languages, small and centred between the Bubbles.
          return (
            <li key={`note-${place}`} className="note">
              {item.text}
            </li>
          );
        }
        const bubble = item.bubble;
        const beneath = wordsBeneath(bubble);
        const cue = speakingCue(bubble);
        const mark = notTranslatedMark(bubble);
        return (
          // A Bubble shows its words in the Target language, then as heard the words that may still change, in grey,
          // or translated the Speaking cue while more may show, and any words heard behind its translation in small
          // text beneath; it shows no voice until its first Saved line.
          <li
            key={bubble.id}
            className={bubbleLook(screen, bubble) === "corrected" ? "bubble corrected" : "bubble"}
            {...(tapped === null ? {} : tappable(() => tapped(bubble.id)))}
          >
            {bubble.voice === 0 ? "" : `${voiceShown(screen, bubble.voice)}: `}
            <Words words={bubble.translated} />
            {bubble.translated.length > 0 && bubble.spoken.length > 0 ? " " : ""}
            <span className="spoken">
              <Words words={bubble.spoken} />
            </span>
            {cue === null ? null : (
              <span className="speaking-cue">
                {bubble.translated.length > 0 ? " " : ""}
                {cue}
              </span>
            )}
            {beneath === null ? null : (
              <div className="beneath">
                <Words words={beneath} />
              </div>
            )}
            {mark === null ? null : <div className="not-translated">{mark}</div>}
          </li>
        );
      })}
    </ol>
  );
}

// What makes a Bubble tappable, by touch or from a keyboard, doing `tap`.
function tappable(tap: () => void) {
  return {
    role: "button",
    tabIndex: 0,
    onClick: tap,
    onKeyDown: (event: KeyboardEvent) => {
      if (event.key === "Enter" || event.key === " ") {
        tap();
      }
    },
  } as const;
}

// `words`, each followed by one space but the last.
export function Words({ words }: { readonly words: readonly string[] }) {
  return words.join(" ");
}
