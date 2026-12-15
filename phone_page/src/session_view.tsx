// What the Phone page shows of a session, its Bubbles and the notes among them, drawn from the screen the pure piece gives. The Phone page draws
// it below its recorder's part, and the Bench's Watching page draws it as the Phone page did.
import type { KeyboardEvent } from "react";
import type { ShownWord } from "./phone_link";
import {
  bubbleLook,
  feedShown,
  notTranslatedMark,
  type Screen,
  SPEAKING_CUE_PULSE,
  speakingCue,
  voiceShown,
  wordsBeneath,
} from "./pure_piece";

/** The feed of `screen`; each Bubble tapped is handed to `tapped` by its id, or to none, on a page that only shows. */
export function SessionView({
  screen,
  reducedMotion,
  tapped,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly reducedMotion: boolean;
  readonly tapped: ((bubble: number) => void) | null;
}) {
  return (
    <>
      <style>{`@keyframes ${SPEAKING_CUE_PULSE} { 50% { opacity: 0.25; } }`}</style>
      <ol style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {feedShown(screen).map((item, place) => {
          if (item.kind === "note") {
            // A change of the session's languages, small and centred between the Bubbles.
            return (
              <li key={`note-${place}`} style={NOTE}>
                {item.text}
              </li>
            );
          }
          const bubble = item.bubble;
          const beneath = wordsBeneath(bubble);
          const cue = speakingCue(bubble, reducedMotion);
          const mark = notTranslatedMark(bubble);
          return (
            // A Bubble shows its words in the Reading language, then as heard the words that may still change, in grey,
            // or translated the Speaking cue while more may show, and any words heard behind its translation in small
            // text beneath; it shows no voice until its first Saved line.
            <li
              key={bubble.id}
              style={{ ...BUBBLE, ...bubbleLook(screen, bubble, reducedMotion) }}
              {...(tapped === null ? {} : tappable(() => tapped(bubble.id)))}
            >
              {bubble.voice === 0 ? "" : `${voiceShown(screen, bubble.voice)}: `}
              <Words words={bubble.translated} />
              {bubble.translated.length > 0 && bubble.spoken.length > 0 ? " " : ""}
              <span style={{ opacity: 0.5 }}>
                <Words words={bubble.spoken} />
              </span>
              {cue === null ? null : (
                <span style={{ letterSpacing: "2px", animation: cue.animation }}>
                  {bubble.translated.length > 0 ? " " : ""}
                  {cue.text}
                </span>
              )}
              {beneath === null ? null : (
                <div style={{ fontSize: "0.8em", opacity: 0.6 }}>
                  <Words words={beneath} />
                </div>
              )}
              {mark === null ? null : <div style={{ fontSize: "0.75em", color: "#9a5b00" }}>{mark}</div>}
            </li>
          );
        })}
      </ol>
    </>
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

// Each Bubble a grey rounded box with space between, like a message in a chat, so no number is needed to tell them apart.
const BUBBLE = {
  backgroundColor: "#f0f0f4",
  borderRadius: "1em",
  padding: "0.5em 0.75em",
  marginBottom: "0.6em",
} as const;

// A note in the feed, a small grey pill between the Bubbles.
const NOTE = {
  textAlign: "center",
  fontSize: "0.75em",
  color: "#4a4d57",
  margin: "0.4em 0 0.8em",
} as const;

// `words`, each followed by one space but the last: each Drowned word in grey, and each Guessed word in italics in
// square brackets, never passing as heard (spec #709).
export function Words({ words }: { readonly words: readonly ShownWord[] }) {
  return words.map((word, place) => (
    <span key={place}>
      {place === 0 ? "" : " "}
      {word.kind === "heard" ? (
        word.text
      ) : (
        <span style={word.kind === "drowned" ? { opacity: 0.5 } : { fontStyle: "italic", opacity: 0.75 }}>
          {word.kind === "guessed" ? `[${word.text}]` : word.text}
        </span>
      )}
    </span>
  ));
}
