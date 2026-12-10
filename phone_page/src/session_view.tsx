// What the Phone page shows of a session, its Bubbles, drawn from the screen the pure piece gives. The Phone page draws
// it below its recorder's part, and the Bench's Watching page draws it as the Phone page did (ADR 158).
import { bubbleLook, type Screen, voiceShown, wordsBeneath } from "./pure_piece";

export function SessionView({
  screen,
  reducedMotion,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly reducedMotion: boolean;
}) {
  return (
    <ol>
      {screen.bubbles.map((bubble) => {
        const beneath = wordsBeneath(bubble);
        return (
          // A Bubble shows its words in the Reading language, then the spoken words not yet translated, or as heard
          // the words that may still change, in grey, and any words heard behind its translation in small text
          // beneath; it shows no voice until its first Saved line.
          <li key={bubble.id} style={bubbleLook(screen, bubble, reducedMotion)}>
            {bubble.voice === 0 ? "" : `${voiceShown(screen, bubble.voice)}: `}
            {bubble.translated}
            {bubble.translated !== "" && bubble.spoken !== "" ? " " : ""}
            <span style={{ opacity: 0.5 }}>{bubble.spoken}</span>
            {beneath === null ? null : <div style={{ fontSize: "0.8em", opacity: 0.6 }}>{beneath}</div>}
          </li>
        );
      })}
    </ol>
  );
}
